"""Tests for server/ops.py (nightly backup) and server/start.sh. Run from the repo root:  py -m pytest

The backup test makes a real pg_dump of the test PostgreSQL's empty "postgres" database, but the
upload to Azure is replaced by a fake, so nothing leaves the laptop or GitHub. Without PostgreSQL or
pg_dump it is skipped (in GitHub Actions both are there).
"""
import importlib
import os
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from server.ops import blob_url, pg_env

ROOT = Path(__file__).resolve().parents[2]
SAS = "https://shoppilotbackup.blob.core.windows.net/backups?sv=2023-11-03&sp=cw&sig=FAKE-KEY-123"
ADMIN = urlparse(os.environ.get("TEST_ADMIN_URL", "postgresql://postgres:postgres@localhost:5432/postgres"))
DB_URL = f"postgresql+psycopg://{ADMIN.username}:{ADMIN.password}@{ADMIN.hostname}:{ADMIN.port or 5432}/postgres"


def start_server(monkeypatch, **env) -> TestClient:
    for name in ("WA_VERIFY_TOKEN", "WA_APP_SECRET", "WA_ACCESS_TOKEN", "WA_PHONE_NUMBER_ID", "JWT_SECRET"):
        monkeypatch.setenv(name, "")
    for name in ("JOBS_SECRET", "BACKUP_SAS_URL", "DATABASE_URL"):
        monkeypatch.setenv(name, env.get(name, ""))
    sys.modules.pop("server.main", None)
    return TestClient(importlib.import_module("server.main").app)


def postgres_ok() -> bool:
    try:
        import psycopg
        psycopg.connect(DB_URL.replace("+psycopg", ""), connect_timeout=3).close()
        return True
    except Exception:
        return False


def test_blob_address_keeps_the_key_after_the_name():
    assert blob_url(SAS, "shoppilot/2026-12-20_0300.dump") == (
        "https://shoppilotbackup.blob.core.windows.net/backups/shoppilot/2026-12-20_0300.dump"
        "?sv=2023-11-03&sp=cw&sig=FAKE-KEY-123")


def test_database_password_goes_in_the_environment_not_the_command():
    env = pg_env("postgresql+psycopg://shoppilot_prod:Pa55-word@db.example.com:5432/shoppilot?sslmode=require")
    assert env["PGPASSWORD"] == "Pa55-word" and env["PGUSER"] == "shoppilot_prod"
    assert env["PGHOST"] == "db.example.com" and env["PGDATABASE"] == "shoppilot" and env["PGSSLMODE"] == "require"


def test_backup_needs_the_secret_and_its_settings(monkeypatch):
    assert start_server(monkeypatch).post("/ops/backup").status_code == 404          # no JOBS_SECRET: no job
    client = start_server(monkeypatch, JOBS_SECRET="s" * 40)
    assert client.post("/ops/backup", headers={"X-Jobs-Secret": "wrong"}).status_code == 403
    r = client.post("/ops/backup", headers={"X-Jobs-Secret": "s" * 40})
    assert r.status_code == 503 and "BACKUP_SAS_URL" in r.json()["detail"]


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="pg_dump is not installed")
def test_backup_dumps_the_database_and_uploads_it(monkeypatch):
    if not postgres_ok():
        if os.environ.get("REQUIRE_DATABASE_TESTS"):
            pytest.fail("REQUIRE_DATABASE_TESTS is set but there is no PostgreSQL at TEST_ADMIN_URL")
        pytest.skip("No PostgreSQL at TEST_ADMIN_URL")
    uploads = []

    def fake_put(url, content, headers, timeout):
        uploads.append((url, content, headers))
        return httpx.Response(201)

    monkeypatch.setattr(httpx, "put", fake_put)
    client = start_server(monkeypatch, JOBS_SECRET="s" * 40, BACKUP_SAS_URL=SAS, DATABASE_URL=DB_URL)
    r = client.post("/ops/backup", headers={"X-Jobs-Secret": "s" * 40})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["file"].startswith("postgres/") and body["file"].endswith(".dump") and body["bytes"] > 0
    url, content, headers = uploads[0]
    assert url.startswith("https://shoppilotbackup.blob.core.windows.net/backups/postgres/") and "sig=" in url
    assert content[:5] == b"PGDMP"                       # pg_dump's own file format, pg_restore reads it
    assert headers["x-ms-blob-type"] == "BlockBlob"
    assert "FAKE-KEY" not in r.text                      # the answer never shows the key


@pytest.mark.skipif(not shutil.which("pg_dump"), reason="pg_dump is not installed")
def test_a_failed_upload_never_shows_the_storage_key(monkeypatch):
    if not postgres_ok():
        pytest.skip("No PostgreSQL at TEST_ADMIN_URL")

    def refused(url, **kwargs):
        raise httpx.ConnectError(f"cannot reach {url}")

    monkeypatch.setattr(httpx, "put", refused)
    client = start_server(monkeypatch, JOBS_SECRET="s" * 40, BACKUP_SAS_URL=SAS, DATABASE_URL=DB_URL)
    r = client.post("/ops/backup", headers={"X-Jobs-Secret": "s" * 40})
    assert r.status_code == 500 and "ConnectError" in r.text and "FAKE-KEY" not in r.text
    monkeypatch.setattr(httpx, "put", lambda url, **kw: httpx.Response(403))
    r = client.post("/ops/backup", headers={"X-Jobs-Secret": "s" * 40})
    assert r.status_code == 500 and "HTTP 403" in r.text and "FAKE-KEY" not in r.text


def test_start_script_runs_migrations_only_when_asked():
    script = (ROOT / "server" / "start.sh").read_bytes()
    assert b"\r\n" not in script                         # Linux line endings, or the image cannot run it
    text = script.decode()
    assert 'if [ "$MIGRATE_ON_START" = "1" ]' in text and "alembic upgrade head" in text
    assert "exec uvicorn server.main:app" in text


def test_health_shows_the_release_tag_on_production(monkeypatch):
    monkeypatch.setenv("RELEASE", "v0.5.0")
    assert start_server(monkeypatch).get("/health").json()["release"] == "v0.5.0"
    monkeypatch.setenv("RELEASE", "")
    assert "release" not in start_server(monkeypatch).get("/health").json()
