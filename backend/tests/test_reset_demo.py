"""WBS Week 6 (Ali): Demo and release - "One command resets a clean demo shop."

These tests run the REAL command (python -m app.reset_demo) on their OWN database (shoppilot_pytest_reset),
because a reset gives the demo shops new ids and would log out every other test."""
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import pytest
from sqlalchemy import create_engine, text

from test_bills import API

BACKEND = Path(__file__).resolve().parents[1]
DB = "shoppilot_pytest_reset"
# 15 invented demo products + the appliance catalogue (one product per data row of the CSV)
APPLIANCES = len((BACKEND / "db" / "demo" / "demo_catalogue_appliances.csv").read_text(encoding="utf-8").splitlines()) - 1
PRODUCTS = 15 + APPLIANCES


def _url(admin_url: str) -> str:
    u = urlparse(admin_url)
    return f"postgresql+psycopg://{u.username}:{u.password}@{u.hostname}:{u.port or 5432}/{DB}"


def _run(db_url: str, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": db_url}
    return subprocess.run([sys.executable, *args], cwd=BACKEND, env=env, input=stdin, text=True,
                          capture_output=True, timeout=300)


@pytest.fixture(scope="module")
def reset_db(client):                       # "client" first: it skips (or fails) when there is no PostgreSQL
    from conftest import ADMIN_URL
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {DB}")
    url = _url(ADMIN_URL)
    for step in (["-m", "alembic", "upgrade", "head"], ["-m", "app.seed_demo"], ["-m", "app.demo_bills"]):
        r = _run(url, *step)
        assert r.returncode == 0, r.stderr[-2000:]
    engine = create_engine(url)
    with engine.begin() as conn:            # a REAL shop with its own data, which a reset must never touch
        sid = conn.execute(text("INSERT INTO shops (name, city, is_demo) VALUES ('Real Shop (not demo)', 'Lahore', false) "
                                "RETURNING id")).scalar_one()
        conn.execute(text("INSERT INTO customers (shop_id, name, phone) VALUES (:s, 'Real Customer', '+923000000911')"),
                     {"s": sid})
    yield url, engine
    engine.dispose()
    with psycopg.connect(ADMIN_URL, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {DB} WITH (FORCE)")


def _snapshot(engine) -> dict:
    with engine.connect() as conn:
        return {
            "demo": [tuple(r) for r in conn.execute(text("""
                SELECT s.name, (SELECT count(*) FROM products p WHERE p.shop_id = s.id),
                       (SELECT count(*) FROM customers c WHERE c.shop_id = s.id),
                       (SELECT string_agg(coalesce(b.bill_no::text, '-') || ' ' || b.status
                                          || CASE WHEN b.delivered_at IS NOT NULL THEN ' delivered' ELSE '' END,
                                          ', ' ORDER BY b.id) FROM bills b WHERE b.shop_id = s.id)
                FROM shops s WHERE s.is_demo ORDER BY s.name"""))],
            "demo_ids": [r[0] for r in conn.execute(text("SELECT id FROM shops WHERE is_demo ORDER BY id"))],
            "real": [tuple(r) for r in conn.execute(text("""
                SELECT s.id, s.name, c.id, c.name FROM shops s JOIN customers c ON c.shop_id = s.id
                WHERE NOT s.is_demo ORDER BY c.id"""))],
            "brands": conn.execute(text("SELECT count(*) FROM brands")).scalar_one(),
        }


def test_reset_gives_the_same_clean_demo_every_time(reset_db):
    url, engine = reset_db
    with engine.begin() as conn:            # make the demo "dirty", like after a rehearsal
        conn.execute(text("""UPDATE products SET retail_price = 1, wholesale_price = NULL WHERE shop_id IN (SELECT id FROM shops WHERE is_demo)"""))
    before = _snapshot(engine)
    r1 = _run(url, "-m", "app.reset_demo", "--yes")
    assert r1.returncode == 0, r1.stdout[-1500:] + r1.stderr[-1500:]
    first = _snapshot(engine)
    r2 = _run(url, "-m", "app.reset_demo", "--yes")
    assert r2.returncode == 0
    second = _snapshot(engine)

    assert first["demo"] == second["demo"]                          # same clean demo every time
    assert first["demo"] == [("ABC Traders (DEMO)", PRODUCTS, 3, "1 confirmed delivered, - sent, - draft"),
                             ("XYZ Electronics (DEMO)", PRODUCTS, 0, None)]
    assert first["demo_ids"] != before["demo_ids"] and second["demo_ids"] != first["demo_ids"]   # new shops
    assert before["real"] == first["real"] == second["real"]       # the real shop is untouched
    assert before["brands"] == first["brands"] == second["brands"]  # shared lists are not added twice
    with engine.connect() as conn:
        prices = conn.execute(text("SELECT min(retail_price) FROM products p JOIN shops s ON s.id = p.shop_id "
                                   "WHERE s.is_demo")).scalar_one()
    assert prices > 1                                               # the "dirty" prices are gone
    assert "Bilal: bill no. 1" in r2.stdout and "+923000000001" in r2.stdout


def test_reset_asks_first_and_no_means_nothing_changes(reset_db):
    url, engine = reset_db
    before = _snapshot(engine)
    r = _run(url, "-m", "app.reset_demo", stdin="no\n")
    assert r.returncode == 1 and "Nothing changed" in r.stdout
    assert _snapshot(engine) == before


def test_a_failed_reset_changes_nothing(reset_db):
    """The old demo is deleted first; if loading the new one fails, everything is rolled back."""
    url, engine = reset_db
    before = _snapshot(engine)
    r = _run(url, "-m", "app.reset_demo", "--yes", "--catalogue", "no_such_file.csv")
    assert r.returncode == 1 and "NOT RESET" in r.stdout
    assert _snapshot(engine) == before


def test_reset_with_catalogue_and_without_bills(reset_db, tmp_path):
    url, engine = reset_db
    extra = tmp_path / "extra.csv"
    extra.write_text("category,brand,model,variant,display_name,unit,colour,retail_price,tax_rate_pct,"
                     "wholesale_price,stock_qty,low_stock_threshold,track_serial,aliases\n"
                     "Charger,Omega,RESET-CH-1,,Omega 25W charger (DEMO),piece,,1500,18,,10,2,false,charger\n",
                     encoding="utf-8")
    try:
        r = _run(url, "-m", "app.reset_demo", "--yes", "--no-bills", "--catalogue", str(extra))
        assert r.returncode == 0, r.stdout[-1500:]
        demo = _snapshot(engine)["demo"]
        assert demo[0] == ("ABC Traders (DEMO)", PRODUCTS + 1, 3, None)        # one more product, no bills
        assert demo[1] == ("XYZ Electronics (DEMO)", PRODUCTS + 1, 0, None)
    finally:
        assert _run(url, "-m", "app.reset_demo", "--yes").returncode == 0    # back to the normal demo
    assert _snapshot(engine)["demo"][0] == ("ABC Traders (DEMO)", PRODUCTS, 3, "1 confirmed delivered, - sent, - draft")


def test_demo_logins_work_after_a_reset(reset_db):
    url, _ = reset_db
    code = ("from fastapi.testclient import TestClient\nfrom app.main import app\nc = TestClient(app)\n"
            f"r = c.post('{API}/auth/login', json={{'phone': '0300-0000001', 'password': 'demo-password'}})\n"
            "h = {'Authorization': 'Bearer ' + r.json()['access_token']}\n"
            f"print(r.status_code, c.get('{API}/bills?status=sent', headers=h).json()['total'])")
    r = _run(url, "-c", code)
    assert r.stdout.split() == ["200", "1"], r.stderr[-1500:]


def test_timer_job_can_reset_the_demo(client, monkeypatch):
    """POST /jobs/reset-demo calls the same reset (faked here, so this test database is not reset)."""
    from app import reset_demo
    from app.config import settings
    calls = []
    monkeypatch.setattr(settings, "jobs_secret", "test-jobs-secret-0123456789")
    monkeypatch.setattr(reset_demo, "reset", lambda conn: calls.append(conn) or {"demo_bills": None})
    assert client.post(f"{API}/jobs/reset-demo").status_code == 403
    r = client.post(f"{API}/jobs/reset-demo", headers={"X-Jobs-Secret": "test-jobs-secret-0123456789"})
    assert r.status_code == 200 and r.json()["job"] == "reset-demo" and len(calls) == 1


def test_runbook_demo_table_matches_the_real_demo(reset_db):
    """docs/RUNBOOK.md section 4 tells the demo team what they will see. Keep it true."""
    url, engine = reset_db
    assert _run(url, "-m", "app.reset_demo", "--yes").returncode == 0
    with engine.connect() as conn:
        rows = {r[0]: r[1:] for r in conn.execute(text("""
            SELECT c.name, b.bill_no, b.status, b.delivered_at IS NOT NULL, ps.paid, ps.due, b.total
            FROM bills b JOIN customers c ON c.id = b.customer_id JOIN bill_payment_status ps ON ps.bill_id = b.id"""))}
    assert rows["Bilal Ahmed (DEMO)"][:5] == (1, "confirmed", True, 100000, 44000)
    assert rows["Usman Raza (DEMO)"][1] == "sent" and rows["Usman Raza (DEMO)"][5] == 75200
    assert rows["Sana Iqbal (DEMO)"][1] == "draft" and rows["Sana Iqbal (DEMO)"][5] == 96000
    runbook = (BACKEND.parent / "docs" / "RUNBOOK.md").read_text(encoding="utf-8")
    for words in ("Bilal Ahmed (DEMO)", "Rs 44,000 still due", "Usman Raza (DEMO)", "Rs 75,200",
                  "Sana Iqbal (DEMO)", "Rs 96,000", "0300-0000001", "0300-0000002"):
        assert words in runbook, words
