"""WBS Week 3 "Security check" (Hannan), with the 2 demo shops:
"The PIN lock works, no passwords appear in logs, one shop never sees another's data, and an invoice
 only goes to its own customer."

The checklist and what each test proves: security/CHECKLIST.md.
A test marked xfail is a FINDING that is not fixed yet: it is reported on every run ("xfailed") and
shows up as "XPASS" the day it is fixed. Then remove the mark and tick it in CHECKLIST.md.
"""
import base64
import hashlib
import hmac
import importlib
import json
import logging
import uuid
import os
import sys
import time
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

API = "/api/v1"
ROOT = Path(__file__).resolve().parents[2]
ENDPOINTS = json.loads((ROOT / "docs" / "api" / "endpoints.json").read_text(encoding="utf-8"))
SAMPLES = ROOT / "docs" / "api" / "samples"
LOGIN = f"{API}/auth/login"


def items(server, h, path):
    r = server.get(f"{API}{path}", headers=h, params={"page_size": 100})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def sample(name):
    p = SAMPLES / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if name and p.exists() else None


@pytest.fixture(scope="module")
def xyz_ids(server, db, xyz):
    """Give the second shop (XYZ) one of everything: an order, a draft bill and a khata payment."""
    product = items(server, xyz, "/products")[0]["id"]
    new = server.post(f"{API}/customers", headers=xyz, json={
        "name": "Security Test (DEMO)", "customer_type": "regular", "phone": "+923000000199",
        "consent": {"status": "opted_in", "method": "dashboard"}})
    assert new.status_code == 201, new.text
    customer = new.json()["id"]
    order = server.post(f"{API}/orders", headers=xyz, json={"source": "whatsapp_text", "order_text": "1 fan"})
    assert order.status_code == 201, order.text
    bill = server.post(f"{API}/orders/{order.json()['id']}/draft-bill", headers=xyz, json={
        "customer_id": customer, "items": [{"product_id": product, "text": "1 fan", "quantity": 1}]})
    assert bill.status_code == 201, bill.text
    paid = server.post(f"{API}/customers/{customer}/payments", headers=xyz, json={"amount": 100, "method": "cash"})
    assert paid.status_code == 201, paid.text
    with db.connect() as conn:
        shop = conn.execute(text("SELECT shop_id FROM bills WHERE id = :b"), {"b": bill.json()["id"]}).scalar()
        payment = conn.execute(text("SELECT max(id) FROM payments WHERE shop_id = :s"), {"s": shop}).scalar()
    return {"product_id": product, "customer_id": customer, "order_id": order.json()["id"],
            "bill_id": bill.json()["id"], "payment_id": payment}


def snapshot(server, h) -> dict:
    """Everything a shop can see about itself."""
    s = {"shop": server.get(f"{API}/shop", headers=h).json()}
    for path in ("/products", "/customers", "/bills"):
        s[path] = items(server, h, path)
    for c in s["/customers"]:
        s[f"khata {c['id']}"] = server.get(f"{API}/customers/{c['id']}/khata", headers=h).json()
    for b in s["/bills"]:
        s[f"bill {b['id']}"] = server.get(f"{API}/bills/{b['id']}", headers=h).json()
    return s


# ------------------------------------------------------------------ one shop never sees another's data
def test_every_request_with_another_shops_id_is_refused_and_changes_nothing(server, abc, xyz, xyz_ids):
    """ABC tries EVERY request in the API list that takes an id, with XYZ's ids (and the sample body)."""
    before = snapshot(server, xyz)
    xyz_name = before["shop"]["name"]
    tried, wrong = 0, []
    for e in ENDPOINTS:
        if "{" not in e["path"] or not e.get("auth", True) or e["path"].startswith("/jobs"):
            continue
        url = API + e["path"].format(**xyz_ids)
        r = server.request(e["method"], url, headers=abc, json=sample(e.get("req")))
        tried += 1
        if r.status_code < 400 or r.status_code >= 500 or xyz_name in r.text:
            wrong.append(f"{e['method']} {e['path']} -> {r.status_code} {r.text[:120]}")
    assert tried >= 15
    assert not wrong, "ABC reached XYZ's data:\n" + "\n".join(wrong)
    assert snapshot(server, xyz) == before, "XYZ's data changed after ABC's requests"


def test_lists_and_reports_show_only_your_own_shop(server, abc, xyz, xyz_ids):
    mine = {p["id"] for p in items(server, abc, "/products")}
    assert xyz_ids["product_id"] not in mine
    assert xyz_ids["customer_id"] not in {c["id"] for c in items(server, abc, "/customers")}
    assert xyz_ids["bill_id"] not in {b["id"] for b in items(server, abc, "/bills")}
    xyz_name = server.get(f"{API}/shop", headers=xyz).json()["name"]
    for path in ("/reports/summary", "/reports/unpaid", "/reports/top-products", "/alerts/low-stock",
                 "/messages/usage"):
        r = server.get(f"{API}{path}", headers=abc)
        assert r.status_code == 200, path
        assert xyz_name not in r.text, path


# ------------------------------------------------------------------ an invoice only goes to its own customer
def test_a_bill_cannot_use_another_shops_customer_or_product(server, abc, xyz_ids):
    order = server.post(f"{API}/orders", headers=abc, json={"source": "whatsapp_text", "order_text": "1 fan"})
    own_product = items(server, abc, "/products")[0]["id"]
    own_customer = items(server, abc, "/customers")[0]["id"]
    oid = order.json()["id"]
    r = server.post(f"{API}/orders/{oid}/draft-bill", headers=abc, json={
        "customer_id": xyz_ids["customer_id"], "items": [{"product_id": own_product, "text": "fan", "quantity": 1}]})
    assert r.status_code in (404, 409, 422), r.text                  # XYZ's customer: refused
    r = server.post(f"{API}/orders/{oid}/draft-bill", headers=abc, json={
        "customer_id": own_customer, "items": [{"product_id": xyz_ids["product_id"], "text": "fan", "quantity": 1}]})
    assert r.status_code in (404, 409, 422), r.text                  # XYZ's product: refused


def test_a_bill_cannot_be_moved_to_another_shops_product(server, abc, xyz_ids):
    order = server.post(f"{API}/orders", headers=abc, json={"source": "whatsapp_text", "order_text": "1 fan"})
    product = items(server, abc, "/products")[0]["id"]
    customer = items(server, abc, "/customers")[0]["id"]
    bill = server.post(f"{API}/orders/{order.json()['id']}/draft-bill", headers=abc, json={
        "customer_id": customer, "items": [{"product_id": product, "text": "fan", "quantity": 1}]}).json()
    r = server.patch(f"{API}/bills/{bill['id']}", headers=abc, json={
        "lines": [{"product_id": xyz_ids["product_id"], "quantity": 1}]})
    assert r.status_code in (404, 409, 422), r.text
    assert server.get(f"{API}/bills/{bill['id']}", headers=abc).json()["lines"][0]["product_id"] == product


# ------------------------------------------------------------------ logins and tokens
def _me(server, token):
    return server.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code


def _b64(d: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


def test_changed_fake_or_old_tokens_are_refused(server, abc, xyz):
    token = abc["Authorization"].split()[1]
    assert _me(server, token) == 200
    claims = jwt.decode(token, options={"verify_signature": False})
    xyz_shop = server.get(f"{API}/shop", headers=xyz).json()["id"]
    secret = os.environ["JWT_SECRET"]
    head, _, sig = token.split(".")
    assert _me(server, f"{head}.{_b64({**claims, 'shop_id': xyz_shop})}.{sig}") == 401        # changed shop
    assert _me(server, jwt.encode({**claims, "shop_id": xyz_shop}, "not-our-secret-" * 3, "HS256")) == 401
    assert _me(server, f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(claims)}.") == 401       # no signature
    assert _me(server, jwt.encode({**claims, "exp": int(time.time()) - 5}, secret, "HS256")) == 401   # expired
    # Even with our real secret, ABC's user with XYZ's shop is refused (the database checks the pair).
    assert _me(server, jwt.encode({**claims, "shop_id": xyz_shop}, secret, "HS256")) == 401
    assert _me(server, "") == 401


def test_wrong_login_does_not_say_which_part_was_wrong(server):
    unknown = server.post(LOGIN, json={"phone": "+923009999999", "password": "whatever-1"})
    wrong = server.post(LOGIN, json={"phone": "+923000000001", "password": "whatever-1"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()


@pytest.mark.xfail(strict=False, reason="FINDING S1 (P1, Ali): no limit on wrong passwords, so a password can be "
                                        "guessed by trying many. See security/CHECKLIST.md")
def test_login_is_locked_after_many_wrong_passwords(server):
    phone = "+923000000002"                          # XYZ: the fixtures already have their tokens
    for i in range(10):
        server.post(LOGIN, json={"phone": phone, "password": f"guess-{i}"})
    r = server.post(LOGIN, json={"phone": phone, "password": "guess-final"})
    assert r.status_code in (423, 429), r.status_code


# ------------------------------------------------------------------ no passwords in logs
def test_no_password_or_token_in_logs_or_error_answers(server, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    good = server.post(LOGIN, json={"phone": "+923000000001", "password": "demo-password"})
    token = good.json()["access_token"]
    server.post(LOGIN, json={"phone": "+923000000001", "password": "Wrong-Secret-123"})
    server.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token}"})
    long_pw = "P" * 80
    too_long = server.post(LOGIN, json={"phone": "+923000000001", "password": long_pw})
    assert too_long.status_code == 422 and long_pw not in too_long.text       # the answer never repeats it
    out, err = capfd.readouterr()
    logs = caplog.text + out + err
    for secret in ("demo-password", "Wrong-Secret-123", long_pw, token, os.environ["JWT_SECRET"]):
        assert secret not in logs


def test_server_log_hides_what_comes_after_the_question_mark():
    from server.main import HideQueryStrings

    assert any(isinstance(f, HideQueryStrings) for f in logging.getLogger("uvicorn.access").filters)
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("10.0.0.1:5000", "GET", "/bot/webhook?hub.verify_token=SECRET1&hub.challenge=9",
                                "1.1", 200), None)
    HideQueryStrings().filter(record)
    assert "SECRET1" not in record.getMessage() and "/bot/webhook?..." in record.getMessage()


def test_bot_does_not_print_customer_messages(monkeypatch, capsys, caplog):
    """Finding S2, fixed by Sarab on 22 Dec 2026: the bot logs only the type and the last 4 digits."""
    bot_log = logging.getLogger("uvicorn.error")            # the bot's logger (other tests may change it)
    monkeypatch.setattr(bot_log, "disabled", False)
    monkeypatch.setattr(bot_log, "level", logging.DEBUG)
    bot_log.addHandler(caplog.handler)
    settings = {"WA_VERIFY_TOKEN": "v", "WA_APP_SECRET": "app-secret", "WA_ACCESS_TOKEN": "t",
                "WA_PHONE_NUMBER_ID": "1"}
    for k, v in settings.items():
        monkeypatch.setenv(k, v)
    sys.modules.pop("bot.webhook", None)
    webhook = importlib.import_module("bot.webhook")

    async def no_send(*args, **kwargs):
        return None

    monkeypatch.setattr(webhook, "send_text", no_send)                 # never call Meta from a test
    monkeypatch.setattr(webhook, "_engine", lambda: None)              # no database: the message is always new
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [{
        "id": f"wamid.SECURITY.{uuid.uuid4().hex}", "from": "923001234567", "type": "text",
        "text": {"body": "Bilal ke liye 2 charger udhaar"}}]}}]}]}).encode()
    sig = "sha256=" + hmac.new(b"app-secret", body, hashlib.sha256).hexdigest()
    try:
        r = TestClient(webhook.app).post("/webhook", content=body, headers={
            "X-Hub-Signature-256": sig, "Content-Type": "application/json"})
        assert r.status_code == 200
        printed = capsys.readouterr()
        out = printed.out + printed.err + caplog.text
    finally:
        sys.modules.pop("bot.webhook", None)
        bot_log.removeHandler(caplog.handler)
    assert "***4567" in out, "the bot did not handle the message, so this test checks nothing"
    assert "Bilal ke liye" not in out and "923001234567" not in out


# ------------------------------------------------------------------ team-only jobs
def test_team_jobs_need_the_secret(server, monkeypatch):
    monkeypatch.delenv("JOBS_SECRET", raising=False)
    for method, path in (("POST", "/ops/backup"), ("GET", "/ops/usage"), ("POST", f"{API}/jobs/expire-bills")):
        assert server.request(method, path).status_code == 404, path      # no secret on the server: no job
    monkeypatch.setenv("JOBS_SECRET", "x" * 40)
    for method, path in (("POST", "/ops/backup"), ("GET", "/ops/usage")):
        assert server.request(method, path, headers={"X-Jobs-Secret": "y" * 40}).status_code == 403, path
