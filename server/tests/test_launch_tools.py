"""Tests for the launch-day tools (WBS Week 5): create_shop.py, load_catalogue.py and launch_check.py.

They run on the fresh test database with the demo shops (Ali's setup in backend/tests/conftest.py).
Without PostgreSQL they are skipped (in GitHub Actions they must run).
"""
import os

import psycopg
import pytest

from backend.tests.conftest import client  # noqa: F401  (Ali's fixture: the backend on the test database)
from counter.tests.conftest import server  # noqa: F401  (the whole server, backend on, bot off)
from server import create_shop as cs
from server import launch_check as lc
from server import load_catalogue as lcat

OWNER_PHONE = "+923009990001"
PASSWORD = "launch-test-password-1"
SHOP = "Launch Test Electronics"

CSV = (b"category,brand,model,variant,display_name,unit,retail_price,tax_rate_pct,stock_qty,low_stock_threshold,aliases\n"
       b"Electric Fan,Alpha,LT-FAN-1,,Alpha LT-FAN-1 Fan,piece,12000,18,5,1,pankha\n"
       b"Small Appliance,Delta,LT-BL-2,,Delta LT-BL-2 Blender,piece,8000,18,3,1,blender\n"
       b"Spaceship,Zeta,LT-X-3,,Zeta LT-X-3,piece,99,18,1,1,\n")


def db_url():
    return cs.plain_url(os.environ["DATABASE_URL"])


class ClientApi(lcat.UploadApi):
    def __init__(self, client):  # noqa: F811
        super().__init__("/api/v1")
        self.client = client

    def send(self, method, path, body):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        r = self.client.request(method, self.base + path, json=body, headers=headers)
        return r.status_code, r.json()

    def upload(self, path, filename, content):
        r = self.client.post(self.base + path, files={"file": (filename, content, "text/csv")},
                             headers={"Authorization": f"Bearer {self.token}"})
        return r.status_code, r.json()


# ------------------------------------------------------------------ create_shop
def test_phone_numbers_are_written_one_way():
    assert cs.phone("0300-1234567") == "+923001234567"
    assert cs.phone("923001234567") == "+923001234567"
    assert cs.phone("+92 300 1234567") == "+923001234567"
    with pytest.raises(SystemExit):
        cs.phone("12345")


def test_refuses_the_test_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@host:5432/shoppilot?sslmode=require")
    with pytest.raises(SystemExit, match="TEST database"):
        cs.main(["--name", SHOP, "--owner-name", "Owner", "--owner-phone", OWNER_PHONE])


def test_refuses_a_demo_name(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@host:5432/shoppilot_prod")
    with pytest.raises(SystemExit, match="real shop name"):
        cs.main(["--name", "New Shop (DEMO)", "--owner-name", "Owner", "--owner-phone", OWNER_PHONE])


def test_dry_run_makes_nothing(client, capsys):  # noqa: F811
    cs.main(["--name", SHOP, "--owner-name", "Owner", "--owner-phone", "0300-9990001"])
    assert "DRY RUN" in capsys.readouterr().out
    with psycopg.connect(db_url()) as conn:
        assert conn.execute("SELECT count(*) FROM shops WHERE name = %s", (SHOP,)).fetchone()[0] == 0


def test_makes_a_real_shop_whose_owner_can_log_in(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("SHOP_OWNER_PASSWORD", PASSWORD)
    monkeypatch.setenv("SHOP_PIN", "4821")
    assert cs.main(["--name", SHOP, "--owner-name", "Launch Owner", "--owner-phone", "0300-9990001",
                    "--plan", "retail", "--pin", "--confirm"]) == 0
    r = client.post("/api/v1/auth/login", json={"phone": OWNER_PHONE, "password": PASSWORD})
    assert r.status_code == 200, r.text
    shop = client.get("/api/v1/shop", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert shop["name"] == SHOP and shop["is_demo"] is False
    assert shop["plan"] == "retail" and shop["monthly_bill_limit"] is None
    with psycopg.connect(db_url()) as conn:
        pin_hash, pw_hash = conn.execute(
            "SELECT s.whatsapp_pin_hash, u.password_hash FROM shops s JOIN users u ON u.shop_id = s.id WHERE s.name = %s",
            (SHOP,)).fetchone()
    assert pin_hash.startswith("$2") and "4821" not in pin_hash            # only a bcrypt hash is kept
    assert pw_hash.startswith("$2") and PASSWORD not in pw_hash


def test_one_phone_one_login(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("SHOP_OWNER_PASSWORD", PASSWORD)
    with pytest.raises(SystemExit, match="already has a login"):
        cs.main(["--name", "Another Shop", "--owner-name", "X", "--owner-phone", OWNER_PHONE, "--confirm"])


# ------------------------------------------------------------------ load_catalogue
def logged_in(client):  # noqa: F811
    api = ClientApi(client)
    api.login(OWNER_PHONE, PASSWORD)
    return api


def product_count(api):
    return api.call("GET", "/products?page_size=1")["total"]


def test_catalogue_dry_run_saves_nothing(client):  # noqa: F811
    api = logged_in(client)
    lines = []
    out = lcat.load(api, "catalogue.csv", CSV, log=lines.append)
    assert out["dry_run"] is True and out["rows_ok"] == 2 and out["rows_with_errors"] == 1
    assert any("Spaceship" in line for line in lines)                        # the bad row is shown
    assert product_count(api) == 0


def test_catalogue_needs_the_exact_shop_name(client):  # noqa: F811
    api = logged_in(client)
    with pytest.raises(SystemExit, match="exact shop name"):
        lcat.load(api, "catalogue.csv", CSV, confirm_name="Launch Test", log=lambda *_: None)
    assert product_count(api) == 0


def test_catalogue_loads_into_the_right_shop_only(client):  # noqa: F811
    api = logged_in(client)
    lcat.load(api, "catalogue.csv", CSV, confirm_name=SHOP, log=lambda *_: None)
    assert product_count(api) == 2
    again = lcat.load(api, "catalogue.csv", CSV, confirm_name=SHOP, log=lambda *_: None)
    assert product_count(api) == 2, again                                  # the same file twice: no doubles
    found = api.call("GET", "/products?search=LT-FAN-1")["items"]
    assert [p["stock_qty"] for p in found] == [5]
    demo = ClientApi(client)
    demo.login("+923000000001", "demo-password")
    assert demo.call("GET", "/products?search=LT-FAN-1")["items"] == []     # not in the demo shop


# ------------------------------------------------------------------ launch_check
def fetch_from(test_client):
    def fetch(method, url, headers=None):
        path = url.split("://", 1)[1]
        path = path[path.index("/"):] if "/" in path else "/"
        r = test_client.request(method, path, headers=headers or {}, follow_redirects=False)
        return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content
    return fetch


def test_launch_check_on_a_test_server(server):  # noqa: F811
    rows = lc.check("http://testserver", fetch=fetch_from(server), test_server=True, origin="http://localhost:5173")
    result = {what: r for r, what, _ in rows}
    assert result["Server answers /health"] == lc.PASS
    assert result["Backend is on"] == lc.PASS
    assert result["Database answers"] == lc.PASS
    assert result["Bills need a login"] == lc.PASS
    assert result["Team-only /ops needs the secret"] == lc.PASS
    assert result["Dashboard http://localhost:5173 may call the API"] == lc.PASS
    assert result["Other websites may not call the API"] == lc.PASS
    assert result["WhatsApp bot is on"] == lc.WARN                          # bot off: only a warning on test
    assert lc.FAIL not in {r for r, what, _ in rows if what != "Version is a real build"}


def test_launch_check_fails_production_without_bot_or_release(server):  # noqa: F811
    rows = lc.check("http://testserver", fetch=fetch_from(server), release="v0.5.0")
    result = {what: r for r, what, _ in rows}
    assert result["WhatsApp bot is on"] == lc.FAIL
    assert result["Release is v0.5.0"] == lc.FAIL
    assert result["Address uses https"] == lc.FAIL


def test_launch_check_stops_when_the_server_is_down():
    rows = lc.check("https://nowhere.example", fetch=lambda *a, **k: (0, {}, b""))
    assert rows == [(lc.FAIL, "Server answers /health", "HTTP 0")]
