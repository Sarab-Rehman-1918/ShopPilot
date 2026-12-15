"""
server/ops.py - jobs for the team, not for shopkeepers. Owner: Abdul Hannan.

    POST /ops/backup   copy the whole database (pg_dump) to Azure Blob Storage   (WBS "Production server", W3)
    GET  /ops/usage    every shop's WhatsApp cost this month, and the cost per bill (WBS "Message counter", W3)

Both need the header  X-Jobs-Secret: <JOBS_SECRET>  (the same secret as Ali's /api/v1/jobs/...).
Without JOBS_SECRET on the server these addresses do not exist (404).
The nightly timer is .github/workflows/nightly-backup.yml. Setup and restore steps: server/PRODUCTION.md.

Settings (Azure App Settings, never in the repo):
    DATABASE_URL     the database to copy (the backend's own setting)
    BACKUP_SAS_URL   address of the private "backups" container with a write-only key (SAS):
                     https://<account>.blob.core.windows.net/backups?sv=...&sp=cw&sig=...
                     Write-only: the server can add a backup but can never read or delete one.
"""
import hmac
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from urllib.parse import quote, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Header, HTTPException, Query

router = APIRouter(prefix="/ops", tags=["Team jobs"], include_in_schema=False)
PKT = ZoneInfo("Asia/Karachi")
MAX_BACKUP_BYTES = 1024 * 1024 * 1024        # 1 GB: one upload; ShopPilot's database is far smaller


def check_secret(given: str | None) -> None:
    secret = os.getenv("JOBS_SECRET", "")
    if not secret:
        raise HTTPException(status_code=404, detail="Not Found")
    if not given or not hmac.compare_digest(given, secret):
        raise HTTPException(status_code=403, detail="Wrong job secret")


# ----------------------------------------------------------------------------------- backup
def pg_env(database_url: str) -> dict:
    """DATABASE_URL (SQLAlchemy style) -> the PG* settings pg_dump reads. The password goes in
    PGPASSWORD, never on the command line, so it cannot show up in a process list or a log."""
    from sqlalchemy.engine import make_url

    u = make_url(database_url)
    env = {"PGHOST": u.host or "localhost", "PGPORT": str(u.port or 5432), "PGUSER": u.username or "",
           "PGPASSWORD": u.password or "", "PGDATABASE": u.database or "",
           "PGSSLMODE": str(u.query.get("sslmode", "prefer")), "PGCONNECT_TIMEOUT": "15"}
    return {**os.environ, **env}


def blob_url(sas_url: str, name: str) -> str:
    """https://acc.blob.core.windows.net/backups?sig=... + name -> .../backups/<name>?sig=..."""
    p = urlsplit(sas_url)
    return urlunsplit((p.scheme, p.netloc, p.path.rstrip("/") + "/" + quote(name), p.query, ""))


def make_backup(database_url: str, sas_url: str) -> dict:
    if not shutil.which("pg_dump"):
        raise RuntimeError("pg_dump is not installed in this image")
    env = pg_env(database_url)
    name = f"{env['PGDATABASE']}/{datetime.now(PKT):%Y-%m-%d_%H%M}.dump"
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "backup.dump")
        # -Fc: one compressed file that pg_restore can load into any empty database.
        done = subprocess.run(["pg_dump", "-Fc", "--no-owner", "--no-privileges", "-f", path],
                              env=env, capture_output=True, text=True, timeout=600)
        if done.returncode != 0:
            raise RuntimeError("pg_dump failed: " + done.stderr.strip()[-500:])
        size = os.path.getsize(path)
        if size > MAX_BACKUP_BYTES:
            raise RuntimeError(f"backup is {size} bytes, more than one upload allows")
        with open(path, "rb") as f:
            data = f.read()
    try:
        r = httpx.put(blob_url(sas_url, name), content=data, timeout=300,
                      headers={"x-ms-blob-type": "BlockBlob", "x-ms-version": "2023-11-03",
                               "Content-Type": "application/octet-stream"})
    except httpx.HTTPError as e:            # never show the address: it holds the key
        raise RuntimeError(f"upload failed ({type(e).__name__})") from None
    if r.status_code != 201:
        raise RuntimeError(f"upload refused by Azure Storage: HTTP {r.status_code}")
    return {"file": name, "bytes": size}


@router.post("/backup")
def backup(x_jobs_secret: str | None = Header(default=None)):
    check_secret(x_jobs_secret)
    database_url, sas_url = os.getenv("DATABASE_URL", ""), os.getenv("BACKUP_SAS_URL", "")
    if not database_url or not sas_url:
        raise HTTPException(status_code=503, detail="Backup is off: DATABASE_URL or BACKUP_SAS_URL is not set")
    try:
        result = make_backup(database_url, sas_url)
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        print("backup failed:", e)
        raise HTTPException(status_code=500, detail=f"Backup failed: {e}")
    print("backup saved:", result["file"], result["bytes"], "bytes")
    return {"job": "backup", **result}


# ----------------------------------------------------------------------------------- usage
@router.get("/usage")
def usage(month: str | None = Query(default=None), x_jobs_secret: str | None = Header(default=None)):
    check_secret(x_jobs_secret)
    if not (os.getenv("DATABASE_URL") and os.getenv("JWT_SECRET")):
        raise HTTPException(status_code=503, detail="The backend is off: DATABASE_URL or JWT_SECRET is not set")
    from backend.app.db import engine
    from counter.usage import all_shops_usage, parse_month

    try:
        m = parse_month(month)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    with engine.begin() as conn:
        return all_shops_usage(conn, m)
