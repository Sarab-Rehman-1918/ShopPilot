"""WBS Week 3 "Message counter" (Hannan): "Count every billed message and its cost for each shop, so the
team sees the real cost per bill. Warn when the monthly budget is near."

Meta's price in the test database (Ali's 0002_reference_data.sql): utility 0.015 USD x 280 = Rs 4.20.
"""
import itertools
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from counter.usage import (_pricing, budget_check, budget_state, log_outgoing, parse_month, rates_for_month,
                           record_status)

API = "/api/v1"
PRICE = 4.2
WAMID = itertools.count(1)


def shop_id(server, h) -> int:
    return server.get(f"{API}/auth/me", headers=h).json()["shop"]["id"]


def usage(server, h, month=None) -> dict:
    r = server.get(f"{API}/messages/usage", headers=h, params={"month": month} if month else None)
    assert r.status_code == 200, r.text
    return r.json()


def sent(db, shop, bill_id=None, template="invoice_pdf") -> str:
    """What the bot does after sending: save the message with Meta's id."""
    wamid = f"wamid.COUNTER{next(WAMID)}"
    with db.begin() as conn:
        assert log_outgoing(conn, shop_id=shop, wa_message_id=wamid, to_phone="+923000000101",
                            message_type="template", template_name=template, bill_id=bill_id)
    return wamid


def status(db, wamid, st, ptype="regular", category="utility") -> dict:
    """What the bot does for each item of 'statuses' in Meta's webhook."""
    item = {"id": wamid, "status": st, "recipient_id": "923000000101"}
    if ptype:
        item["pricing"] = {"billable": ptype == "regular", "pricing_model": "PMP", "type": ptype,
                           "category": category}
    with db.begin() as conn:
        return record_status(conn, item)


def set_budget(server, h, rupees):
    r = server.patch(f"{API}/shop", headers=h, json={"monthly_message_budget_pkr": rupees})
    assert r.status_code == 200, r.text


# ------------------------------------------------------------------ counting
def test_an_invoice_costs_once_and_only_when_delivered(server, db, abc):
    shop = shop_id(server, abc)
    before = usage(server, abc)
    wamid = sent(db, shop)
    assert status(db, wamid, "sent")["cost_pkr"] == 0                 # sent is not charged yet
    assert status(db, wamid, "delivered")["cost_pkr"] == PRICE
    assert status(db, wamid, "read")["cost_pkr"] == PRICE              # reading costs nothing more
    assert status(db, wamid, "delivered")["status"] == "read"          # a late or repeated webhook
    after = usage(server, abc)
    assert after["messages_out"] == before["messages_out"] + 1
    assert after["billable_delivered"] == before["billable_delivered"] + 1
    assert after["cost_pkr"] == pytest.approx(before["cost_pkr"] + PRICE)
    assert after["by_category"]["utility"]["count"] == before["by_category"].get("utility", {}).get("count", 0) + 1


def test_free_and_failed_messages_cost_nothing(server, db, abc):
    shop = shop_id(server, abc)
    before = usage(server, abc)["cost_pkr"]
    free = sent(db, shop, template=None)
    assert status(db, free, "delivered", ptype="free_customer_service", category="service")["cost_pkr"] == 0
    failed = sent(db, shop)
    r = status(db, failed, "failed", ptype=None)
    assert r["status"] == "failed" and r["cost_pkr"] == 0
    assert usage(server, abc)["cost_pkr"] == pytest.approx(before)


def test_messages_that_are_not_ours_are_ignored(db):
    assert status(db, "wamid.NOT_IN_THE_LOG", "delivered")["found"] is False
    assert status(db, "", "delivered")["found"] is False
    assert record_status_with(db, {"id": "x", "status": "deleted"})["found"] is False


def record_status_with(db, item):
    with db.begin() as conn:
        return record_status(conn, item)


def test_a_message_is_saved_once(server, db, abc):
    shop = shop_id(server, abc)
    with db.begin() as conn:
        assert log_outgoing(conn, shop_id=shop, wa_message_id="wamid.TWICE", to_phone="+923000000101",
                            message_type="text")
        assert not log_outgoing(conn, shop_id=shop, wa_message_id="wamid.TWICE", to_phone="+923000000101",
                                message_type="text")


# ------------------------------------------------------------------ budget
def test_budget_warning_comes_once_at_80_percent_and_once_when_used_up(server, db, xyz):
    shop = shop_id(server, xyz)
    assert usage(server, xyz)["cost_pkr"] == 0                        # fresh test database
    set_budget(server, xyz, 10)                                       # warn at Rs 8, used up at Rs 10
    warns = [status(db, sent(db, shop), "delivered")["warn"] for _ in range(4)]   # Rs 4.2, 8.4, 12.6, 16.8
    assert warns == [None, "BUDGET_NEAR", "BUDGET_REACHED", None]
    u = usage(server, xyz)
    assert u["budget_state"] == "reached" and u["budget_pkr"] == 10 and u["budget_used_pct"] == 168.0
    with db.begin() as conn:
        assert budget_check(conn, shop)["state"] == "reached"
    set_budget(server, xyz, None)                                     # no budget: never a warning
    assert status(db, sent(db, shop), "delivered")["warn"] is None
    assert usage(server, xyz)["budget_state"] == "no_budget"


def test_warning_text_is_the_bot_message(server, db, xyz):
    shop = shop_id(server, xyz)
    spent = usage(server, xyz)["cost_pkr"]
    # 80% of the budget is between what is spent now and what is spent after one more message (Rs 4.2)
    set_budget(server, xyz, round(max((spent + 2) / 0.8, spent + 5), 2))
    r = status(db, sent(db, shop), "delivered")
    assert r["warn"] == "BUDGET_NEAR"
    assert r["text"].startswith("Is mahine WhatsApp ka kharch Rs ") and "budget" in r["text"]
    set_budget(server, xyz, None)


def test_budget_states():
    assert budget_state(0, None) == "no_budget"
    assert budget_state(7.99, 10) == "ok"
    assert budget_state(8, 10) == "near"
    assert budget_state(10, 10) == "reached"
    assert budget_state(0, 0) == "reached"                            # budget 0 = send no billed messages


# ------------------------------------------------------------------ the dashboard's answer
def test_usage_has_the_fields_of_the_api_list(server, abc):
    u = usage(server, abc)
    # Ali's sample (docs/api/samples/messages_usage.response.json), without its "note"
    for key in ("month", "messages_in", "messages_out", "billable_delivered", "billable_without_rate",
                "by_category", "cost_pkr", "budget_pkr", "cost_per_confirmed_bill_pkr", "rates_used"):
        assert key in u, key
    assert u["month"] == datetime.now(ZoneInfo("Asia/Karachi")).strftime("%Y-%m")   # this month, Pakistan time
    utility = [r for r in u["rates_used"] if r["category"] == "utility"]
    assert utility and utility[-1]["price_pkr"] == PRICE


def test_each_shop_sees_only_its_own_messages(server, db, abc, xyz):
    before = usage(server, xyz)["messages_out"]
    sent(db, shop_id(server, abc))
    assert usage(server, xyz)["messages_out"] == before


def test_usage_needs_a_login_and_a_good_month(server, abc):
    assert server.get(f"{API}/messages/usage").status_code == 401
    r = server.get(f"{API}/messages/usage", headers=abc, params={"month": "2026-13"})
    assert r.status_code == 422 and r.json()["error"]["details"]["fields"][0]["field"] == "month"
    empty = usage(server, abc, "2025-01")
    assert empty["messages_out"] == 0 and empty["cost_pkr"] == 0 and empty["cost_per_confirmed_bill_pkr"] is None


def a_bill(server, h) -> int:
    """A draft bill made through the API, as the bot does after an order."""
    product = server.get(f"{API}/products", headers=h).json()["items"][0]["id"]
    customer = server.get(f"{API}/customers", headers=h).json()["items"][0]["id"]
    order = server.post(f"{API}/orders", headers=h, json={"source": "whatsapp_text", "order_text": "1 fan"})
    assert order.status_code == 201, order.text
    bill = server.post(f"{API}/orders/{order.json()['id']}/draft-bill", headers=h, json={
        "customer_id": customer, "items": [{"product_id": product, "text": "1 fan", "quantity": 1}]})
    assert bill.status_code == 201, bill.text
    return bill.json()["id"]


def test_real_cost_per_bill(server, db, abc):
    bill_id = a_bill(server, abc)
    shop = shop_id(server, abc)
    for _ in range(2):                                                 # the invoice and the payment check
        status(db, sent(db, shop, bill_id=bill_id), "delivered")
    with db.connect() as conn:
        cost = conn.execute(text("SELECT sum(cost_pkr) FROM message_log WHERE bill_id = :b"), {"b": bill_id}).scalar()
    assert float(cost) == pytest.approx(2 * PRICE)
    u = usage(server, abc)
    assert u["bills_with_messages"] >= 1 and u["message_cost_per_bill_pkr"] > 0


# ------------------------------------------------------------------ rates and Meta's words
def test_a_new_meta_price_counts_from_its_day(db):
    with db.begin() as conn:
        conn.execute(text("INSERT INTO whatsapp_rates (valid_from, category, price_usd, usd_to_pkr, note) "
                          "VALUES ('2027-01-15', 'utility', 0.0200, 280, 'test')"))
        rates = [r for r in rates_for_month(conn, date(2027, 1, 1)) if r["category"] == "utility"]
        assert [(r["valid_from"], r["price_pkr"]) for r in rates] == [("2026-10-01", 4.2), ("2027-01-15", 5.6)]
        conn.execute(text("DELETE FROM whatsapp_rates WHERE note = 'test'"))


def test_meta_pricing_words():
    assert _pricing({"pricing": {"type": "regular", "category": "utility"}}) == ("regular", "utility")
    assert _pricing({"pricing": {"billable": True, "category": "UTILITY"}}) == ("regular", "utility")
    assert _pricing({"pricing": {"billable": False, "category": "service"}}) == ("free_customer_service", "service")
    assert _pricing({"pricing": {"type": "Bad Word!", "category": "x-y"}}) == (None, None)
    assert _pricing({}) == (None, None)


def test_month_words():
    assert parse_month("2026-12") == date(2026, 12, 1)
    for bad in ("2026-13", "12-2026", "2026-1", "x"):
        with pytest.raises(ValueError):
            parse_month(bad)


# ------------------------------------------------------------------ the team's view
def test_team_usage_needs_the_jobs_secret(server, monkeypatch):
    monkeypatch.delenv("JOBS_SECRET", raising=False)
    assert server.get("/ops/usage").status_code == 404
    monkeypatch.setenv("JOBS_SECRET", "team-secret-for-tests")
    assert server.get("/ops/usage", headers={"X-Jobs-Secret": "wrong"}).status_code == 403
    r = server.get("/ops/usage", headers={"X-Jobs-Secret": "team-secret-for-tests"})
    assert r.status_code == 200, r.text
    body = r.json()
    names = {s["name"] for s in body["shops"]}
    assert any("ABC" in n for n in names) and any("XYZ" in n for n in names)
    assert body["total"]["cost_pkr"] == pytest.approx(sum(s["cost_pkr"] for s in body["shops"])
                                                      + body["no_shop"]["cost_pkr"])
