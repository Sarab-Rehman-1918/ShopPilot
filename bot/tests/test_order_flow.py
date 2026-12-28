"""Tests for bot/order_flow.py: a forwarded order until the bill is on the customer's phone.
Real: Ali's database and billing, Hannan's PDF and counter, Abbas's matcher and customer finder.
Fake: WhatsApp (nothing is sent) and Gemini (PARSER below). Needs PostgreSQL; runs on GitHub.
Run from the repo root:   py -m pytest bot/tests"""
import hashlib
import hmac
import itertools
import json
import os
import sys
import time

import pytest
from sqlalchemy import create_engine, text

from ai.parser_schema import OrderItem, ParsedMessage
from bot.set_pin import set_pin
from bot.tests.test_webhook import post, start, texts

OWNER, MUNSHI, STRANGER = "923000000001", "923009990001", "923009990002"      # OWNER: ABC Traders (DEMO)
BILAL, USMAN, SANA = "923000000101", "923000000102", "923000000103"
IDS = itertools.count(1)
FAN = OrderItem(text="2 Alpha FN-100", item="fan", brand="Alpha", model="FN-100", quantity=2)
WASHER = OrderItem(text="1 Beta 140A", item="washing machine", brand="Beta", model="WM-140A")
NONSENSE = OrderItem(text="1 jahaz", item="jahaz")


def order(*items, name=None):
    return ParsedMessage(intent="order", customer_name=name, items=list(items))


PARSER = {"2 Alpha FN-100": order(FAN), "Bilal bhai 2 Alpha FN-100": order(FAN, name="Bilal"),
          "1 Beta 140A": order(WASHER), "1 jahaz": order(NONSENSE), "bilal ko 1 jahaz": order(NONSENSE, name="Bilal"),
          "بلال": ParsedMessage(intent="unknown", customer_name="Bilal"),
          "9 Alpha FN-100": order(FAN.model_copy(update={"text": "9 Alpha FN-100", "quantity": 9})),
          "1 dozen Beta 140A black": order(WASHER.model_copy(update={"details": ["black"], "unit": "box"}))}


class Phone:
    def __init__(self, web, meta, engine):
        self.web, self.meta, self.engine = web, meta, engine

    def send(self, sender, body, forwarded=False):
        self.raw(sender, "text", {"body": body}, context={"forwarded": True} if forwarded else {})

    def raw(self, sender, kind, content, **more):
        self.meta.sent.clear()
        self.meta.ids.clear()
        post(self.web, {"id": f"wamid.FLOW{next(IDS)}", "from": sender, "type": kind, kind: content, **more})

    def pick(self, sender, row_id):
        self.raw(sender, "interactive", {"type": "list_reply", "list_reply": {"id": row_id}})

    def tap(self, sender, button):
        self.raw(sender, "interactive", {"type": "button_reply", "button_reply": {"id": button}})

    def rows(self):
        return next(m for m in self.meta.sent if m["type"] == "interactive")["interactive"]["action"]["sections"][0]["rows"]

    def to(self, phone):
        return [m for m in self.meta.sent if m["to"] == phone]

    def sql(self, q, **p):
        with self.engine.begin() as conn:
            r = conn.execute(text(q), p)
            return r.all() if r.returns_rows else None


@pytest.fixture
def phone(client, monkeypatch):
    url = os.environ["DATABASE_URL"]
    web, meta = start(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", url)
    from ai import parser
    from bot import order_flow
    monkeypatch.setattr(parser, "parse_message", lambda m: PARSER.get(m, ParsedMessage(intent="unknown")))
    monkeypatch.setitem(order_flow.SETTINGS, "NAME_WAIT_SECONDS", 0.3)
    engine = create_engine(url)
    p = Phone(web, meta, engine)

    def clear():
        p.sql("DELETE FROM bot_sessions")
        p.sql("DELETE FROM message_log WHERE direction = 'in' AND id NOT IN "
              "(SELECT message_id FROM orders WHERE message_id IS NOT NULL)")
        # Messages of earlier tests must not use up today's limit (bot/limits.py).
        p.sql("UPDATE message_log SET created_at = now() - interval '2 days' WHERE direction = 'out' AND bill_id IS NULL")
        p.sql("DELETE FROM whatsapp_consents WHERE method = 'whatsapp_reply'")
        # Confirmed bills take fans out of the stock: count it back to 6, the demo number.
        p.sql("""INSERT INTO stock_movements (shop_id, product_id, movement_type, quantity_change, reason)
                 SELECT p.shop_id, p.id, 'adjustment', 6 - p.stock_qty, 'Bot tests' FROM products p
                 JOIN shops s ON s.id = p.shop_id WHERE s.name LIKE 'ABC%' AND p.model = 'FN-100' AND p.stock_qty <> 6""")
    clear()
    with web:                                              # keeps the "ask for the name" timer alive
        yield p
    clear()
    engine.dispose()
    sys.modules.pop("bot.webhook", None)


def test_forward_then_name_sends_the_bill_to_the_customer(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    assert phone.meta.sent == []                            # waits a little for the name
    phone.send(OWNER, "Bilal bhai")
    (bill,) = phone.to(BILAL)
    assert phone.to(OWNER) == [] and len(phone.meta.read) == 2          # blue ticks instead of a message
    assert bill["type"] == "template" and bill["template"]["name"] == "invoice_pdf"
    header, body, confirm, _ = bill["template"]["components"]
    values = [p["text"] for p in body["parameters"]]
    assert values[0] == "Bilal Ahmed (DEMO)" and values[1] == "ABC Traders (DEMO)"
    assert b"%PDF" in phone.meta.uploads[-1]
    (row,) = phone.sql("SELECT b.id, b.status, b.total, l.shop_id, l.template_name FROM bills b "
                       "JOIN message_log l ON l.bill_id = b.id WHERE l.wa_message_id = :w", w=phone.meta.ids[0])
    assert row.status == "sent" and row.shop_id and row.template_name == "invoice_pdf"
    assert values[2] == f"{row.total:,.0f}" and confirm["parameters"][0]["payload"] == f"CONFIRM:{row.id}"
    time.sleep(0.5)                                         # the timer must not ask for the name now
    assert len(phone.meta.sent) == 1


def test_order_and_name_in_one_delivery(phone):
    """WhatsApp can hand over the forwarded order and the name together."""
    post(phone.web, {"id": "wamid.TWO-A", "from": OWNER, "type": "text", "text": {"body": "2 Alpha FN-100"},
                     "context": {"forwarded": True}},
         {"id": "wamid.TWO-B", "from": OWNER, "type": "text", "text": {"body": "Sana"}})
    assert len(phone.to(SANA)) == 1 and phone.to(OWNER) == []


def test_asks_for_the_name_when_it_does_not_come(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    time.sleep(0.8)
    assert "kis customer" in texts(phone.meta)[0] and len(phone.meta.sent) == 1


def test_a_new_order_instead_of_the_name(phone):
    """The old order is dropped, and the new one is not taken for a customer's name."""
    phone.send(OWNER, "1 Beta 140A")
    phone.send(OWNER, "2 Alpha FN-100")
    assert len(phone.meta.sent) == 1 and "chhor diya" in texts(phone.meta)[0] and "1 Beta 140A" in texts(phone.meta)[0]
    phone.send(OWNER, "Bilal")
    assert len(phone.to(BILAL)) == 1
    (line,) = phone.sql("SELECT i.description FROM bill_items i ORDER BY i.id DESC LIMIT 1")
    assert "FN-100" in line.description
    phone.send(OWNER, "1 Beta 140A")
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")          # has a name too: goes at once, and not the old order
    assert len(phone.to(BILAL)) == 1
    (line,) = phone.sql("SELECT i.description FROM bill_items i ORDER BY i.id DESC LIMIT 1")
    assert "FN-100" in line.description


def test_a_contact_already_saved_can_be_picked_for_the_waiting_order(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Waqas")
    phone.raw(OWNER, "contacts", [{"name": {"formatted_name": "Bilal"}, "phones": [{"wa_id": BILAL}]}])
    phone.pick(OWNER, phone.rows()[0]["id"])
    assert len(phone.to(BILAL)) == 1


def test_a_name_heard_a_little_wrong_is_offered(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Oosmaan Raza")
    assert phone.to(USMAN) == [] and "Usman" in phone.rows()[0]["title"]
    phone.pick(OWNER, phone.rows()[0]["id"])
    assert len(phone.to(USMAN)) == 1


def test_close_names():
    from bot.order_flow import close_names
    people = [{"id": i, "name": n} for i, n in enumerate(["Bilal Ahmed (DEMO)", "Sarab Jazz", "Hamza"])]
    assert [c["name"] for c in close_names("Saurabh Jazz", people)] == ["Sarab Jazz"]
    assert [c["name"] for c in close_names("Humza", people)] == ["Hamza"]
    assert close_names("Zubair", people) == close_names("بلال", people) == []


def test_a_name_with_a_phone_number_is_not_an_order(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Hamza 03009990077")
    assert "save nahi" in texts(phone.meta)[0]
    phone.send(OWNER, "Bilal")                              # the order was still waiting
    assert len(phone.to(BILAL)) == 1


def test_no_blue_ticks_when_something_broke(phone, monkeypatch):
    from bot.order_flow import Chat

    async def broken(self):
        raise RuntimeError
    monkeypatch.setattr(Chat, "shopkeeper", broken)
    phone.send(OWNER, "2 Alpha FN-100")
    assert phone.meta.read == [] and len(phone.to(OWNER)) == 1


def test_a_silent_message_can_be_switched_on_again(phone, monkeypatch):
    from bot import order_flow
    monkeypatch.setattr(order_flow, "SILENT", set())
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    assert "bhej diya" in phone.to(OWNER)[0]["text"]["body"]


def test_a_name_inside_a_forwarded_order_is_never_used(phone):
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100", forwarded=True)
    assert phone.to(BILAL) == []
    phone.send(OWNER, "Usman")
    assert phone.to(BILAL) == [] and len(phone.to(USMAN)) == 1


def test_typed_order_with_name_goes_at_once_and_uses_buttons_if_customer_wrote_today(phone):
    phone.send(BILAL, "salam")
    assert phone.meta.sent == []
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    (bill,) = phone.to(BILAL)
    assert bill["type"] == "interactive" and "{{" not in bill["interactive"]["body"]["text"]
    assert bill["interactive"]["header"]["document"]["filename"].endswith(".pdf")
    body = bill["interactive"]["body"]["text"]
    lines = body.split("\n")
    assert lines[:2] == ["🏪 *ABC Traders (DEMO)*", "👤 Bilal Ahmed (DEMO)"] and "• 2 × Alpha FN-100" in body
    assert any(x.startswith("💰 *TOTAL: Rs ") for x in lines)
    numbers = [x for x in lines if x.startswith("`") and x.endswith("`")]
    assert len(numbers) == 2 and lines.index(numbers[1]) > lines.index(numbers[0]) + 1      # each on its own line


def test_the_longest_invoice_text_keeps_the_payment_part():
    from datetime import datetime, timezone
    from bot.order_flow import invoice_card
    bill = {"customer": {"name": "C" * 200}, "shop": {"name": "S" * 200}, "total": 1234567.89,
            "expires_at": datetime.now(timezone.utc),
            "lines": [{"quantity": 99999, "description": "Item " + "x" * 90, "line_total": 1234567.89}] * 30,
            "payment_details": [{"method": "bank_transfer", "bank_name": "Bank " * 9, "account_number": "PK36SCBL0000001123456702",
                                 "account_title": "T" * 90}] * 4}
    card = invoice_card(bill, True)
    assert len(card) <= 1024 and card.count("`PK36SCBL0000001123456702`") == 4 and card.endswith("yahan bhejein")


def test_a_long_bill_is_cut_and_the_lines_stay():
    from bot.messages import fit_lines, item_lines
    lines = [{"quantity": 1, "description": f"Fan {i} " + "x" * 90, "line_total": 1000} for i in range(9)]
    shown = item_lines(lines).split("\n")
    assert len(shown) == 7 and shown[-1].startswith("• +3 aur") and all(len(x) < 90 for x in shown)
    assert fit_lines("a\nb", 10) == "a\nb" and len(fit_lines("a\n" * 50, 10)) <= 10


def test_name_in_urdu(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "بلال")
    assert len(phone.to(BILAL)) == 1


def test_two_customers_fit_then_pick(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "demo")
    rows = phone.rows()
    assert len(rows) == 3 and all(len(r["title"]) <= 24 for r in rows)
    phone.pick(OWNER, next(r["id"] for r in rows if r["title"].startswith("Sana")))
    assert len(phone.to(SANA)) == 1
    phone.pick(OWNER, rows[0]["id"])                        # an old list: nothing happens
    assert phone.meta.sent == []


def test_unknown_name_then_contact_card(phone):
    new = "923009990055"
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Zubair")
    assert "save nahi" in texts(phone.meta)[0] and "ijazat" in texts(phone.meta)[0]
    phone.raw(OWNER, "contacts", [{"name": {"formatted_name": "Zubair Hall Road"}, "phones": [{"wa_id": new}]}])
    assert len(phone.to(new)) == 1 and phone.to(OWNER) == []           # the waiting order goes at once


def test_another_persons_contact_does_not_get_the_waiting_bill(phone):
    other = "923009990044"
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Waqas")
    phone.raw(OWNER, "contacts", [{"name": {"formatted_name": "Kashif Rana"}, "phones": [{"wa_id": other}]}])
    assert phone.to(other) == [] and phone.rows()[0]["title"] == "Kashif Rana"      # he is asked, not guessed
    phone.send(OWNER, "Kashif")                             # the order was still waiting
    assert len(phone.to(other)) == 1


def test_contact_card_is_saved_with_one_message(phone):
    phone.raw(OWNER, "contacts", [{"name": {"formatted_name": "Nadeem"}, "phones": [{"phone": "0300-9990077"}]}])
    assert len(phone.meta.sent) == 1 and "1 naye customer save" in texts(phone.meta)[0]
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Nadeem")
    assert len(phone.to("923009990077")) == 1


def test_contact_card_with_the_question_switched_on(phone, monkeypatch):
    import bot.order_flow
    monkeypatch.setattr(bot.order_flow, "ASK_CONTACT_CONSENT", True)
    phone.raw(OWNER, "contacts", [{"name": {"formatted_name": "Nadeem"}, "phones": [{"phone": "0300-9990066"}]}])
    phone.tap(OWNER, "NO:0")
    assert phone.sql("SELECT 1 FROM customers WHERE phone = '+923009990066'") == []
    phone.tap(OWNER, "YES:0")                               # too late
    assert phone.sql("SELECT 1 FROM customers WHERE phone = '+923009990066'") == [] and phone.meta.sent == []


def test_unsure_item_is_asked_never_guessed(phone):
    phone.send(OWNER, "1 Beta 140A", forwarded=True)
    phone.send(OWNER, "Bilal")
    assert phone.to(BILAL) == [] and "Kaun sa item" in phone.meta.sent[0]["interactive"]["body"]["text"]
    black = next(r for r in phone.rows() if "Black" in r["description"])
    phone.pick(OWNER, black["id"])
    assert len(phone.to(BILAL)) == 1


def test_unknown_item_then_typed_again(phone):
    phone.send(OWNER, "bilal ko 1 jahaz")
    assert "samajh nahi" in texts(phone.meta)[0]
    phone.send(OWNER, "2 Alpha FN-100")
    assert len(phone.to(BILAL)) == 1
    (line,) = phone.sql("SELECT i.description, i.quantity FROM bill_items i ORDER BY i.id DESC LIMIT 1")
    assert line.quantity == 2 and "FN-100" in line.description


def test_a_unit_that_does_not_fit_is_asked(phone):
    phone.send(OWNER, "1 dozen Beta 140A black", forwarded=True)
    phone.send(OWNER, "Bilal")
    assert phone.to(BILAL) == [] and len(phone.rows()) == 1


def test_stock_warning_but_bill_still_goes(phone):
    phone.send(OWNER, "9 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "Bilal")
    assert "stock mein 6" in texts(phone.meta)[0] and len(phone.to(BILAL)) == 1


def test_cancel_second_order_and_time_out(phone):
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.send(OWNER, "1 Beta 140A", forwarded=True)
    assert "Pichle order" in texts(phone.meta)[0]
    phone.send(OWNER, "cancel")
    assert "chhor diya" in texts(phone.meta)[0]
    assert phone.sql("SELECT status FROM orders ORDER BY id DESC LIMIT 1")[0].status == "cancelled"
    phone.send(OWNER, "2 Alpha FN-100", forwarded=True)
    phone.sql("UPDATE bot_sessions SET expires_at = now() - interval '1 minute'")
    phone.send(OWNER, "Bilal")
    assert len(phone.meta.sent) == 1 and "mukammal nahi" in texts(phone.meta)[0]


def test_customer_who_wrote_stop_gets_nothing(phone):
    phone.send(BILAL, "STOP")
    assert "koi message nahi" in texts(phone.meta)[0]
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    (pdf,) = phone.meta.sent
    assert pdf["to"] == OWNER and pdf["type"] == "document" and "band kiye" in pdf["document"]["caption"]
    phone.raw(OWNER, "contacts", [{"name": {"formatted_name": "Bilal"}, "phones": [{"wa_id": BILAL}]}])      # the shopkeeper cannot undo STOP
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    assert phone.to(BILAL) == []
    phone.send(BILAL, "start")
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    assert len(phone.to(BILAL)) == 1


def test_budget_used_up_sends_the_pdf_to_the_shopkeeper(phone):
    phone.sql("UPDATE shops SET monthly_message_budget_pkr = 0 WHERE name LIKE 'ABC%'")
    try:
        phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
        assert [m["to"] for m in phone.meta.sent] == [OWNER] and phone.meta.sent[0]["type"] == "document"
    finally:
        phone.sql("UPDATE shops SET monthly_message_budget_pkr = NULL WHERE name LIKE 'ABC%'")


def test_invoice_refused_at_once(phone):
    phone.meta.fail_to = BILAL
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    assert [m["type"] for m in phone.to(OWNER)] == ["document"] and "nahi pohncha" in phone.meta.sent[0]["document"]["caption"]


def test_invoice_fails_later(phone):
    phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    wamid = phone.meta.ids[0]
    phone.meta.sent.clear()
    for _ in range(2):                                      # Meta may repeat itself: the shopkeeper hears it once
        body = json.dumps({"entry": [{"changes": [{"value": {"statuses": [
            {"id": wamid, "status": "failed", "errors": [{"code": 131026}]}]}}]}]}).encode()
        sig = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
        assert phone.web.post("/webhook", content=body, headers={"X-Hub-Signature-256": sig}).status_code == 200
    assert [(m["to"], m["type"]) for m in phone.meta.sent] == [(OWNER, "document")]


def test_pin_links_one_phone_and_locks_after_three_mistakes(phone):
    with phone.engine.begin() as conn:
        set_pin(conn, "ABC Traders (DEMO)", "4821")
        set_pin(conn, "XYZ Electronics (DEMO)", "7316")
        with pytest.raises(SystemExit):
            set_pin(conn, "XYZ Electronics (DEMO)", "4821")  # already used by the other shop
    phone.send(MUNSHI, "salam")
    assert "PIN likhein" in texts(phone.meta)[0]
    phone.send(MUNSHI, "salam")
    assert phone.meta.sent == []                            # told once a day
    phone.send(MUNSHI, "4821")
    assert "ABC Traders" in texts(phone.meta)[0]
    phone.send(MUNSHI, "Bilal bhai 2 Alpha FN-100")
    assert len(phone.to(BILAL)) == 1 and phone.to(MUNSHI) == []
    for guess in ("1111", "2222"):
        phone.send(STRANGER, guess)
        assert "PIN ghalat" in texts(phone.meta)[0]
    phone.send(STRANGER, "3333")
    assert "30 minute" in texts(phone.meta)[0]
    phone.send(STRANGER, "4821")                            # right, but locked (kept in the database)
    assert phone.meta.sent == []
    assert phone.sql("SELECT role FROM bot_sessions WHERE phone = :p", p="+" + STRANGER)[0].role == "unknown"
    phone.sql("UPDATE bot_sessions SET expires_at = now() - interval '1 minute' WHERE phone = :p", p="+" + STRANGER)
    phone.send(STRANGER, "7316")
    assert "XYZ Electronics" in texts(phone.meta)[0]
    phone.sql("UPDATE shops SET whatsapp_pin_hash = NULL")


def test_the_other_shops_customers_are_never_found(phone):
    phone.send("923000000002", "Bilal bhai 2 Alpha FN-100")  # XYZ's owner; Bilal belongs to ABC
    assert phone.to(BILAL) == [] and "save nahi" in texts(phone.meta)[0]


def test_nothing_private_in_the_log(phone, monkeypatch, caplog, capsys):
    import logging
    logger = logging.getLogger("uvicorn.error")
    monkeypatch.setattr(logger, "disabled", False)
    monkeypatch.setattr(logger, "propagate", True)
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        phone.send(OWNER, "Bilal bhai 2 Alpha FN-100")
    out = caplog.text + "".join(capsys.readouterr())
    assert "Bilal" not in out and BILAL not in out and OWNER not in out and "FN-100" not in out
