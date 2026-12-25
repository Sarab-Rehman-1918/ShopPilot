"""Tests for ai/trial_results.py: the counting on made-up rows, and the reading on the demo database (skipped
without PostgreSQL, or without the backend folder)."""

from datetime import date, datetime, timedelta, timezone

import pytest

from ai.tests.test_chat_commands import USMAN, client, shop  # noqa: F401  (the demo shop, rolled back)
from ai.trial_results import MOST_CONTACTS, load, measure, read_sheet, report, write_contacts, write_sheet

T0 = datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc)
FAN = {"text": "2 Alpha FN-100", "item": "fan", "brand": "Alpha", "model": "FN-100", "quantity": 2}
WASHER = {"text": "1 Beta WM-140A", "item": "washing machine", "brand": "Beta", "model": "WM-140A"}


KAMRAN, NASIR, KEEPER = "+923000000901", "+923000000902", "+923000000903"


def message(phone, kind, status, cost=0, direction="out", billable=None):
    return {"direction": direction, "counterpart_phone": phone, "message_type": kind, "status": status,
            "is_billable": cost > 0 if billable is None else billable, "cost_pkr": cost}


def order(n, items, source="whatsapp_text", typed="Kamran"):
    return {"id": n, "source": source, "order_text": f"order {n}", "customer_name_typed": typed, "status": "billed",
            "parsed": {"intent": "order", "items": items}, "created_at": T0}


def bill(n, status="confirmed", customer_id=1, minutes=10, paid=None, **more):
    return {"id": 100 + n, "order_id": n, "bill_no": n, "status": status, "total": 500, "change_count": 0,
            "customer_id": customer_id, "customer": "Kamran Raza", "delivered_at": None,
            "confirmed_at": T0 + timedelta(minutes=minutes) if status == "confirmed" else None,
            "payment_status": "paid" if paid else "unpaid", "paid_at": T0 + timedelta(minutes=paid) if paid else None, **more}


def data():
    return {
        "orders": [order(1, [FAN]), order(2, [FAN, WASHER], "whatsapp_voice"), order(3, [FAN], typed=None),
                   order(4, [{**FAN, "text": "1 jahaz", "item": "jahaz", "brand": None, "model": None}]), order(5, [FAN])],
        "bills": [bill(1, paid=30), bill(2, customer_id=2, paid=50, change_count=1), bill(3), bill(4), bill(5, "expired")],
        "lines": [{"bill_id": 100 + b, "line_no": n, "product_id": p, "description": "x", "quantity": 1}
                  for b, n, p in ((1, 1, 1), (2, 1, 1), (2, 2, 3), (3, 1, 1), (4, 1, 2), (5, 1, 1))],
        "customers": [{"id": 1, "name": "Kamran Raza", "business_name": None, "area": None},
                      {"id": 2, "name": "Nasir Saddar", "business_name": None, "area": None}],
        "products": [{"id": 1, "display_name": "Alpha FN-100 Fan", "brand": "Alpha", "model": "FN-100", "category": "Electric Fan"},
                     {"id": 2, "display_name": "Beta WM-140A Washing Machine", "brand": "Beta", "model": "WM-140A", "category": "Washing Machine"},
                     {"id": 3, "display_name": "Beta WM-200 Washing Machine", "brand": "Beta", "model": "WM-200", "category": "Washing Machine"}],
        "people": [{"phone": KAMRAN, "name": "Kamran Raza", "kind": "Customer"}, {"phone": NASIR, "name": "Nasir Saddar", "kind": "Customer"},
                   {"phone": KEEPER, "name": "Test Keeper", "kind": "Shopkeeper"}],
        "messages": [message(KAMRAN, "audio", "received", direction="in"), message(KAMRAN, "template", "delivered", 4),
                     message(NASIR, "template", "read", 6), message(NASIR, "template", "failed", 0, billable=True)],
    }


def test_counts():
    m = measure(data())
    assert (m["orders"], m["bills"], m["confirmed"], m["paid"], m["changed"]) == (5, 5, 4, 2, 1)
    assert m["not confirmed"] == {"expired": 1}
    assert m["items"]["text"] == {"right": 2, "asked": 1}                # the jahaz was asked about
    assert m["items"]["voice"] == {"right": 1, "wrong": 1}               # the washer became another one
    assert m["customers"] == {"right": 2, "wrong": 1, "name not saved": 1}
    assert (m["voice orders"], m["voice notes"]) == (1, 1)
    assert m["to payment"] == {"count": 2, "middle": 40, "fastest": 30, "slowest": 50}
    assert (m["messages sent"], m["messages charged"], m["messages failed"]) == (3, 2, 1)
    assert m["cost"] == 10 and m["cost per bill"] == 2.5


def test_report_and_an_empty_trial():
    words = report(measure(data()), "Test Shop", date(2026, 12, 30), date(2027, 1, 2), meta_bill=9)
    assert "3 of 4 (75%), asked the shopkeeper 1 times" in words and "Rs 2.50" in words and "+1.00" in words
    assert "not saved for 1 bills" in words and "Kamran" not in words    # totals only, no names
    nothing = {k: [] for k in data()}
    assert "none yet" in report(measure(nothing), "Test Shop", date(2026, 12, 30), date(2027, 1, 2))


def test_cost_per_contact(tmp_path):
    d = data()
    d["messages"] += [message(KEEPER, "text", "read"), message("+923000000999", "text", "sent"), message(KAMRAN, "text", "read")]
    m = measure(d)
    assert [(c["contact"], c["sent"], c["charged"], c["cost"]) for c in m["contacts"]] == [
        ("Customer 1", 2, 1, 6), ("Customer 2", 2, 1, 4), ("Shopkeeper 1", 1, 0, 0), ("Unknown number 1", 1, 0, 0)]
    assert sum(c["cost"] for c in m["contacts"]) == m["cost"]
    words = report(m, "Test Shop", date(2026, 12, 30), date(2027, 1, 2))
    assert "| Customer 1 | 2 | 1 | Rs 6.00 | 60% |" in words
    assert "Nasir" not in words and "+92" not in words                   # names and numbers only in the file
    path = tmp_path / "contacts.csv"
    assert write_contacts(m["contacts"], path) == 4
    assert "Customer 1,Nasir Saddar,'+923000000902,2,1,6.0" in path.read_text(encoding="utf-8-sig")
    with pytest.raises(FileExistsError):
        write_contacts(m["contacts"], path)


def test_many_contacts_are_added_up_in_one_row():
    d = data()
    d["messages"] = [message(f"+92300{n:07}", "template", "read", 2) for n in range(MOST_CONTACTS + 5)]
    words = report(measure(d), "Test Shop", date(2026, 12, 30), date(2027, 1, 2))
    assert "| 5 others | 5 | 5 | Rs 10.00 | 20% |" in words


def test_sheet_is_written_marked_and_read(tmp_path):
    d, path = data(), tmp_path / "check.csv"
    d["orders"][0]["order_text"] = "=1+1"
    assert write_sheet(d, path) == 5
    words = path.read_text(encoding="utf-8-sig")
    assert "'=1+1" in words
    with pytest.raises(FileExistsError):
        write_sheet(d, path)
    rows = words.splitlines()
    rows[1] = rows[1][:-1] + "yes,no"
    path.write_text("\n".join(rows), encoding="utf-8-sig")
    assert read_sheet(path) == {"items": (0, 1), "customers": (1, 1)}


def test_reads_the_real_database(shop):  # noqa: F811
    from backend.app.demo_bills import _bill
    from backend.app.routers.bills import confirm_bill, send_bill
    from backend.app.routers.payments import BillPaymentIn, bill_payment
    from sqlalchemy import text
    name = shop.sql("SELECT name FROM shops WHERE id = :s", s=shop.user.shop_id).scalar_one()
    today = shop.sql("SELECT (now() AT TIME ZONE 'Asia/Karachi')::date").scalar_one()
    before = measure(load(shop.conn, name, today, today))
    b = _bill(shop.conn, shop.user, order_text="Usman 2 Alpha FN-100", typed="Usman", source="whatsapp_voice",
              customer_id=shop.customers[USMAN],
              items=[{"product_id": shop.products["FN-100"], "text": "2 Alpha FN-100", "quantity": 2, "needs_review": False}])
    shop.conn.execute(text("UPDATE orders SET parsed = CAST(:p AS jsonb) WHERE id = (SELECT order_id FROM bills WHERE id = :b)"),
                      {"b": b["id"], "p": '{"intent": "order", "items": [{"text": "2 Alpha FN-100", "item": "fan", '
                                          '"brand": "Alpha", "model": "FN-100", "quantity": 2}]}'})
    shop.conn.execute(text("""INSERT INTO message_log (shop_id, direction, wa_message_id, counterpart_phone, message_type,
        status, pricing_type, pricing_category) VALUES (:s, 'out', 'trial-test', :p, 'template', 'delivered', 'regular', 'utility')"""),
        {"s": shop.user.shop_id, "p": USMAN})
    send_bill(b["id"], shop.user, shop.conn)
    confirm_bill(b["id"], shop.user, shop.conn)
    bill_payment(b["id"], BillPaymentIn(amount=float(b["total"]), method="cash"), shop.user, shop.conn)
    after = measure(load(shop.conn, name, today, today))
    for key in ("orders", "bills", "confirmed", "paid", "voice orders"):
        assert after[key] == before[key] + 1, key
    assert after["items"]["voice"]["right"] == before["items"]["voice"]["right"] + 1
    assert after["customers"]["right"] == before["customers"]["right"] + 1
    assert after["to payment"] is not None
    usman = next(c for c in after["contacts"] if c["phone"] == USMAN)
    assert usman["contact"].startswith("Customer") and usman["name"] and usman["charged"] >= 1
    assert after["cost"] > before["cost"] and usman["cost"] > 0
    tomorrow = today + timedelta(days=1)
    assert measure(load(shop.conn, name, tomorrow, tomorrow))["orders"] == 0
