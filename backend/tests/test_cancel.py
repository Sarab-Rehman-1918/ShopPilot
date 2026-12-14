"""WBS Week 5 (Ali): Bill cancel.
"Cancelling a bill puts stock and khata back exactly as they were." [Reverse entries in one transaction]"""
from sqlalchemy import text

from test_bills import API, _balance, _draft, _ids, _ready_bill, _sample, _stock


def _cancel(client, h, bill_id, reason="Customer changed mind (DEMO)", **extra):
    return client.post(f"{API}/bills/{bill_id}/cancel", headers=h, json={"reason": reason, **extra})


def _confirmed(client, h, **kw):
    b = _ready_bill(client, h, **kw)
    assert client.post(f"{API}/bills/{b['id']}/confirm", headers=h).status_code == 200
    return client.get(f"{API}/bills/{b['id']}", headers=h).json()


def test_cancel_puts_stock_and_khata_back_exactly(client, abc):
    prods, custs = _ids(client, abc)
    bilal = custs["+923000000101"]
    stock0, bal0 = _stock(client, abc, prods["FN-100"]), _balance(client, abc, bilal)
    b = _confirmed(client, abc, qty=3)
    assert _stock(client, abc, prods["FN-100"]) == stock0 - 3 and _balance(client, abc, bilal) == bal0 + b["total"]
    r = _cancel(client, abc, b["id"])
    assert r.status_code == 200
    body = r.json()
    assert set(body) == set(_sample("bill_cancel.response"))
    assert body["status"] == "cancelled" and body["cancelled_at"] and body["cancel_reason"] == "Customer changed mind (DEMO)"
    assert body["bill_no"] == b["bill_no"]                      # the number stays used: no gaps are re-filled
    assert _stock(client, abc, prods["FN-100"]) == stock0
    assert _balance(client, abc, bilal) == bal0
    first = client.get(f"{API}/products/{prods['FN-100']}/stock-movements?page_size=100", headers=abc).json()
    last_page = (first["total"] + 99) // 100                  # history is oldest first: read the LAST page
    moves = client.get(f"{API}/products/{prods['FN-100']}/stock-movements?page_size=100&page={last_page}",
                       headers=abc).json()["items"]
    assert [m["movement_type"] for m in moves[-2:]] == ["sale", "sale_cancel"]
    assert moves[-1]["quantity_change"] == 3
    khata = client.get(f"{API}/customers/{bilal}/khata", headers=abc).json()["entries"]
    assert khata[-1]["entry_type"] == "sale_cancel" and khata[-1]["credit"] == b["total"]


def test_cancel_twice_changes_nothing(client, abc):
    prods, custs = _ids(client, abc)
    b = _confirmed(client, abc)
    first = _cancel(client, abc, b["id"]).json()
    stock1, bal1 = _stock(client, abc, prods["FN-100"]), _balance(client, abc, custs["+923000000101"])
    second = _cancel(client, abc, b["id"], reason="Tapped again")
    assert second.status_code == 200 and second.json()["cancelled_at"] == first["cancelled_at"]
    assert second.json()["cancel_reason"] == first["cancel_reason"]
    assert _stock(client, abc, prods["FN-100"]) == stock1 and _balance(client, abc, custs["+923000000101"]) == bal1


def test_paid_money_stays_as_credit_or_is_refunded(client, abc):
    _, custs = _ids(client, abc)
    bilal = custs["+923000000101"]
    bal0 = _balance(client, abc, bilal)
    keep = _confirmed(client, abc, qty=2)
    client.post(f"{API}/bills/{keep['id']}/payments", headers=abc, json={"amount": 5000, "method": "cash"})
    _cancel(client, abc, keep["id"])
    assert _balance(client, abc, bilal) == bal0 - 5000          # the 5,000 is now the customer's credit

    bal1 = _balance(client, abc, bilal)
    back = _confirmed(client, abc, qty=2)
    client.post(f"{API}/bills/{back['id']}/payments", headers=abc, json={"amount": 5000, "method": "cash"})
    r = _cancel(client, abc, back["id"], refund_payments=True).json()
    assert _balance(client, abc, bilal) == bal1                 # exactly as before this bill
    assert r["paid"] == 0.0 and [p["status"] for p in r["payments"]] == ["reversed"]
    khata = client.get(f"{API}/customers/{bilal}/khata", headers=abc).json()["entries"]
    assert [e["entry_type"] for e in khata[-4:]] == ["sale", "payment", "payment_reversal", "sale_cancel"]


def test_waiting_screenshot_is_rejected_and_cannot_be_paid_later(client, abc):
    _, custs = _ids(client, abc)
    b = _confirmed(client, abc, phone="+923000000102")
    pay = client.post(f"{API}/bills/{b['id']}/payments", headers=abc,
                      json={"method": "bank_transfer", "proof_media_id": f"TEST-CANCEL-{b['id']}"}).json()["payment"]
    _cancel(client, abc, b["id"])
    r = client.post(f"{API}/payments/{pay['id']}/check", headers=abc, json={"result": "paid"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_checked"
    assert client.get(f"{API}/bills/{b['id']}", headers=abc).json()["payments"][0]["status"] == "rejected"


def test_draft_and_sent_bills_are_only_marked_cancelled(client, abc):
    prods, _ = _ids(client, abc)
    stock0 = _stock(client, abc, prods["FN-100"])
    sent = _ready_bill(client, abc)
    draft = _draft(client, abc, items=[{"product_id": prods["FN-100"], "text": "fan", "quantity": 1, "match_confidence": 1}])
    for b in (sent, draft):
        r = _cancel(client, abc, b["id"]).json()
        assert r["status"] == "cancelled" and r["bill_no"] is None
    assert _stock(client, abc, prods["FN-100"]) == stock0
    r = client.post(f"{API}/bills/{sent['id']}/confirm", headers=abc)
    assert r.status_code == 409 and r.json()["error"]["code"] == "bill_not_confirmable"


def test_cancelled_bill_cannot_be_paid_sent_changed_or_delivered(client, abc):
    b = _confirmed(client, abc)
    _cancel(client, abc, b["id"])
    assert client.post(f"{API}/bills/{b['id']}/payments", headers=abc,
                       json={"amount": 100, "method": "cash"}).json()["error"]["code"] == "bill_not_confirmed"
    assert client.post(f"{API}/bills/{b['id']}/send", headers=abc).json()["error"]["code"] == "bill_not_sendable"
    assert client.patch(f"{API}/bills/{b['id']}", headers=abc,
                        json={"show_tax": False}).json()["error"]["code"] == "bill_not_editable"
    assert client.post(f"{API}/bills/{b['id']}/deliver", headers=abc).json()["error"]["code"] == "bill_not_confirmed"


def test_cancelled_sale_leaves_the_reports(client, abc):
    before = client.get(f"{API}/reports/summary?period=today", headers=abc).json()
    b = _confirmed(client, abc)
    _cancel(client, abc, b["id"])
    after = client.get(f"{API}/reports/summary?period=today", headers=abc).json()
    assert after["bills_confirmed"] == before["bills_confirmed"] and after["sales_total"] == before["sales_total"]


def test_walk_in_and_service_bill_cancel(client, xyz):
    prods, _ = _ids(client, xyz)
    stock0 = _stock(client, xyz, prods["AC-18INV"])
    b = _draft(client, xyz, items=[
        {"product_id": prods["AC-18INV"], "text": "AC", "quantity": 1, "match_confidence": 1},
        {"product_id": prods["SERVICE-AC-INSTALL"], "text": "fitting", "quantity": 1, "match_confidence": 1}])
    client.post(f"{API}/bills/{b['id']}/confirm", headers=xyz)
    client.post(f"{API}/bills/{b['id']}/payments", headers=xyz, json={"amount": b["total"], "method": "cash"})
    r = _cancel(client, xyz, b["id"], refund_payments=True)
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert _stock(client, xyz, prods["AC-18INV"]) == stock0


def test_cancel_needs_a_reason_and_is_written_in_the_audit_log(client, abc, xyz):
    b = _confirmed(client, abc)
    assert _cancel(client, abc, b["id"], reason="").status_code == 422
    assert client.post(f"{API}/bills/{b['id']}/cancel", headers=abc, json={}).status_code == 422
    assert _cancel(client, xyz, b["id"]).status_code == 404                 # other shop
    _cancel(client, abc, b["id"], reason="Wrong model sent (DEMO)")
    from app.db import engine
    with engine.connect() as conn:
        row = conn.execute(text("SELECT action, new_values FROM audit_logs WHERE table_name = 'bills' AND row_id = :id"),
                           {"id": b["id"]}).mappings().one()
    assert row["action"] == "bill.cancelled" and row["new_values"]["reason"] == "Wrong model sent (DEMO)"
