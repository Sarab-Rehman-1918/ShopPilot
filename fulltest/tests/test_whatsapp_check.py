"""The WhatsApp checker (fulltest/whatsapp_check.py), on the test database with the demo shops.

The tests play the bot: they make the bills through the backend the way the bot does after a forwarded order,
then check that the checker passes right bills and catches a wrong quantity, a missing payment and wrong stock.
Without PostgreSQL they are skipped (in GitHub Actions they must run).
"""
import json
import uuid
from decimal import Decimal

import pytest

from backend.tests.conftest import client  # noqa: F401  (Ali's fixture: the backend on the test database)
from fulltest import run_full_test as ft, whatsapp_check as wa
from fulltest.tests.test_full_test import SET, ClientApi

TEST_SET = json.loads(SET.read_text(encoding="utf-8"))


def new_phone_b(api):
    """Phone B's customer, as the bot saves it from a contact card."""
    name = f"WA Test {uuid.uuid4().hex[:6]}"
    phone = "+92399" + str(uuid.uuid4().int)[:7]                     # a made-up number, never a real one
    api.call("POST", "/customers", {"name": name, "customer_type": "regular", "phone": phone,
                                    "consent": {"status": "opted_in", "method": "contact_card"}})
    return name


def play_bot(api, order, cust_id, pid_of, quantity_plus=0, pay=True):
    """What the bot does for one order on the sheet: draft, send, change, confirm, screenshot, Paid / Not paid."""
    items = [dict(i) for i in order["items"]]
    items[0]["quantity"] += quantity_plus
    made = api.call("POST", "/orders", {"source": order["source"], "order_text": order["order_text"],
                                        "customer_name_typed": "phone B",
                                        "wa_message_id": f"wamid.WATEST.{uuid.uuid4().hex}"})
    bill = api.call("POST", f"/orders/{made['id']}/draft-bill", {"customer_id": cust_id, "items": [
        {"product_id": pid_of[(i["model"], i["variant"])], "text": i["model"], "quantity": i["quantity"],
         "match_confidence": 0.95} for i in items]})
    api.call("POST", f"/bills/{bill['id']}/send")
    if order["change"]:
        items[0]["quantity"] += 1
        api.call("PATCH", f"/bills/{bill['id']}", {"customer_change_request": True, "lines": [
            {"product_id": pid_of[(i["model"], i["variant"])], "quantity": i["quantity"]} for i in items]})
        api.call("POST", f"/bills/{bill['id']}/send")
    api.call("POST", f"/bills/{bill['id']}/confirm")
    kind = wa.pay_of(order)
    if kind != "none" and pay:
        shot = api.call("POST", f"/bills/{bill['id']}/payments",
                        {"method": "bank_transfer", "proof_media_id": f"WATEST-{uuid.uuid4().hex}"})
        api.call("POST", f"/payments/{shot['payment']['id']}/check", {"result": kind})
    return bill["id"]


def pick(n_paid=1, n_not_paid=1, n_none=1, with_change=True):
    """A few text orders with every payment kind and (if there is one) a change."""
    text = [o for o in TEST_SET["orders"] if o["source"] == "whatsapp_text"]
    out = []
    for kind, n in (("paid", n_paid), ("not_paid", n_not_paid), ("none", n_none)):
        out += [o for o in text if wa.pay_of(o) == kind and not o["change"]][:n]
    if with_change:
        out.append(next(o for o in text if o["change"]))
    return out


@pytest.fixture()
def setup(client):  # noqa: F811
    api = ClientApi(client)
    api.login(TEST_SET["shop_phone"], "demo-password")
    name = new_phone_b(api)
    return api, name


def test_sheet_has_every_order_and_what_to_do():
    rows = wa.sheet_rows(wa.pick_orders(TEST_SET), "Ayesha Test")
    assert len(rows) == 30 and all(r["type_name"] == "Ayesha Test" for r in rows)
    changed = [r for r in rows if r["change_text"]]
    assert changed and all("ki jagah" in r["change_text"] for r in changed)
    assert {r["payment"] for r in rows} == set(wa.PAY_TEXT.values())
    both = wa.sheet_rows(wa.pick_orders(TEST_SET, voice=True), "Ayesha Test")
    assert len(both) == 50
    voice = [r for r in both if r["how"].startswith("record")]
    assert len(voice) == 20 and all(r["order_text"].startswith("Ayesha Test ke liye ") for r in voice), \
        "a voice note is the shopkeeper's own words: it must name phone B, not a demo customer"
    assert not any(r["order_text"].startswith("Ayesha Test") for r in both if r not in voice)
    assert [r["id"] for r in wa.sheet_rows(wa.pick_orders(TEST_SET, only="F02,F01"), "x")] == ["F01", "F02"]


def test_unknown_order_id_is_refused():
    with pytest.raises(SystemExit, match="Not in the set"):
        wa.pick_orders(TEST_SET, only="F01,F99")


def test_right_bills_pass_with_stock_and_khata(setup):
    api, name = setup
    orders = pick()
    snap = wa.start(api, TEST_SET, orders, name, "demo-password")
    pid_of = wa.product_ids(api, orders)
    for o in orders:
        play_bot(api, o, snap["customer"]["id"], pid_of)
    rows, end = wa.check(api, TEST_SET, snap, "demo-password")
    assert [r["result"] for r in rows] == ["Pass"] * len(orders), [r.get("problems") for r in rows]
    assert all(s["ok"] for s in end["stock"]) and end["khata"]["ok"]
    assert not end["extra_bills"]
    unpaid = sum(Decimal(str(r["total"])) for r, o in zip(rows, orders) if wa.pay_of(o) != "paid")
    assert Decimal(end["khata"]["now"]) - Decimal(end["khata"]["before"]) == unpaid


def test_a_wrong_quantity_and_a_missing_payment_are_caught(setup):
    api, name = setup
    orders = pick(n_paid=2, n_not_paid=0, n_none=0, with_change=False)
    snap = wa.start(api, TEST_SET, orders, name, "demo-password")
    pid_of = wa.product_ids(api, orders)
    play_bot(api, orders[0], snap["customer"]["id"], pid_of, quantity_plus=1)     # the parser read one too many
    play_bot(api, orders[1], snap["customer"]["id"], pid_of, pay=False)           # Paid was never tapped
    rows, end = wa.check(api, TEST_SET, snap, "demo-password")
    assert rows[0]["result"] == "Fail" and "no bill with exactly these items" in rows[0]["problems"]
    assert rows[1]["result"] == "Fail" and "paid" in rows[1]["problems"]
    assert len(end["extra_bills"]) == 1                    # the wrong bill is shown, not hidden
    assert all(s["ok"] for s in end["stock"]) and end["khata"]["ok"]   # stock and khata follow the real bills


def test_wrong_stock_is_caught(setup):
    api, name = setup
    orders = pick(n_paid=0, n_not_paid=0, n_none=1, with_change=False)
    snap = wa.start(api, TEST_SET, orders, name, "demo-password")
    pid = next(iter(snap["stock"]))
    if snap["stock"][pid] is None:
        pytest.skip("this product's stock is not tracked")
    snap["stock"][pid] += 5                                # as if 5 went missing outside a bill
    play_bot(api, orders[0], snap["customer"]["id"], wa.product_ids(api, orders))
    rows, end = wa.check(api, TEST_SET, snap, "demo-password")
    assert rows[0]["result"] == "Pass"
    bad = [s for s in end["stock"] if not s["ok"]]
    assert len(bad) == 1 and bad[0]["model"] == ft.product(api, int(pid))["model"]


def test_refuses_a_shop_that_is_not_demo(setup, monkeypatch):
    api, name = setup
    real = api.call

    def call(method, path, body=None, expect=(200, 201)):
        out = real(method, path, body, expect)
        return {**out, "is_demo": False} if path == "/shop" else out

    monkeypatch.setattr(api, "call", call)
    with pytest.raises(SystemExit, match="not a DEMO shop"):
        wa.start(api, TEST_SET, pick(), name, "demo-password")


def test_start_needs_phone_b_saved(setup):
    api, _ = setup
    with pytest.raises(SystemExit, match="contact"):
        wa.start(api, TEST_SET, pick(), "Nobody By This Name", "demo-password")
