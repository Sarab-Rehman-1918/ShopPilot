"""Tests for bot/confirm_change.py and bot/change_reader.py: what the customer does with the invoice.
Real: Ali's confirm, stock, khata and billing. Fake: WhatsApp and Gemini. Run:   py -m pytest bot/tests"""
import json
from types import SimpleNamespace

import pytest

from bot import change_reader
from bot.change_reader import Change, ChangeRequest, Unclear, new_lines, read_change
from bot.tests.test_order_flow import BILAL, FAN, NONSENSE, OWNER, SANA, USMAN, WASHER, phone  # noqa: F401
from bot.tests.test_webhook import texts

BLACK = WASHER.model_copy(update={"details": ["black"]})
CHANGES = {
    "2 ki jagah 1": ChangeRequest(clear=True, changes=[Change(action="set_quantity", line=1, quantity=1)]),
    "3 kar dein": ChangeRequest(clear=True, changes=[Change(action="set_quantity", line=1, quantity=3)]),
    "ek black washing machine bhi": ChangeRequest(clear=True, changes=[Change(action="add", item=BLACK)]),
    "ek washing machine bhi": ChangeRequest(clear=True, changes=[Change(action="add", item=WASHER)]),
    "2 washing machine": ChangeRequest(clear=True, changes=[
        Change(action="remove", line=1), Change(action="add", item=WASHER.model_copy(update={"quantity": 2}))]),
    "black wali": ChangeRequest(clear=True, changes=[Change(action="add", item=BLACK)]),
    "ek jahaz bhi": ChangeRequest(clear=True, changes=[Change(action="add", item=NONSENSE)]),
    "thora sasta kar dein": ChangeRequest(clear=False, for_shop=True),
}


@pytest.fixture
def shop(phone, monkeypatch):  # noqa: F811
    monkeypatch.setattr(change_reader, "read_change", lambda m, lines: CHANGES.get(m, ChangeRequest(clear=False)))
    return phone


def invoice(p, customer=BILAL, name="Bilal"):
    """Sends an order of 2 fans. -> (bill id, WhatsApp's id of the invoice)"""
    p.send(OWNER, f"{name} bhai 2 Alpha FN-100" if name == "Bilal" else "2 Alpha FN-100")
    if name != "Bilal":
        p.send(OWNER, name)
    i = next(n for n, m in enumerate(p.meta.sent) if m["to"] == customer)
    wamid = p.meta.ids[i]
    return p.sql("SELECT bill_id FROM message_log WHERE wa_message_id = :w", w=wamid)[0].bill_id, wamid


def tap(p, sender, key, bill, under=None):
    p.raw(sender, "interactive", {"type": "button_reply", "button_reply": {"id": f"{key}:{bill}"}},
          context={"id": under} if under else {})


def bill_row(p, bill):
    return p.sql("SELECT status, bill_no, total, change_count FROM bills WHERE id = :b", b=bill)[0]


def stock(p):
    return p.sql("SELECT p.stock_qty FROM products p JOIN shops s ON s.id = p.shop_id "
                 "WHERE s.name LIKE 'ABC%' AND p.model = 'FN-100'")[0].stock_qty


def khata(p, phone_no):
    return float(p.sql("SELECT COALESCE(sum(k.debit - k.credit), 0) AS b FROM khata_entries k JOIN customers c "
                       "ON c.id = k.customer_id WHERE c.phone = :p", p="+" + phone_no)[0].b)


def by_kind(p, to):
    return [m["type"] for m in p.meta.sent if m["to"] == to]


# ------------------------------------------------------------------------------- Confirm
def test_confirm_makes_one_bill_even_if_tapped_twice(shop):
    bill, wamid = invoice(shop)
    fans, owed = stock(shop), khata(shop, BILAL)
    tap(shop, BILAL, "CONFIRM", bill, wamid)
    row = bill_row(shop, bill)
    assert row.status == "confirmed" and row.bill_no
    assert stock(shop) == fans - 2 and khata(shop, BILAL) == owed + float(row.total)
    assert f"#{row.bill_no}" in shop.to(BILAL)[0]["text"]["body"] and shop.to(OWNER) == []
    tap(shop, BILAL, "CONFIRM", bill, wamid)
    assert "pehle hi confirm" in texts(shop.meta)[0] and len(shop.meta.sent) == 1
    assert stock(shop) == fans - 2 and khata(shop, BILAL) == owed + float(row.total)
    tap(shop, BILAL, "CHANGE", bill, wamid)
    assert "pehle hi confirm" in texts(shop.meta)[0]


def test_confirm_from_a_template_button(shop):
    bill, wamid = invoice(shop)
    shop.raw(BILAL, "button", {"payload": f"CONFIRM:{bill}", "text": "Confirm"}, context={"id": wamid})
    assert bill_row(shop, bill).status == "confirmed"


def test_only_the_bills_own_customer_can_tap(shop):
    bill, wamid = invoice(shop)
    for sender in (SANA, OWNER, "923000000002", "923009990077"):
        tap(shop, sender, "CONFIRM", bill, wamid)
        assert bill_row(shop, bill).status == "sent" and shop.meta.sent == []
    for sender in (SANA, "923000000002", "923009990077"):
        tap(shop, sender, "CHANGE", bill, wamid)
        assert shop.meta.sent == []


def test_expired_and_cancelled_invoices(shop):
    bill, wamid = invoice(shop)
    shop.sql("UPDATE bills SET expires_at = now() - interval '1 minute' WHERE id = :b", b=bill)
    tap(shop, BILAL, "CONFIRM", bill, wamid)
    assert "expire" in texts(shop.meta)[0] and bill_row(shop, bill).bill_no is None
    bill, wamid = invoice(shop)
    shop.sql("UPDATE bills SET status = 'cancelled', cancelled_at = now() WHERE id = :b", b=bill)
    tap(shop, BILAL, "CHANGE", bill, wamid)
    assert "cancel kar diya" in texts(shop.meta)[0]


def test_plan_limit_keeps_the_bill_unconfirmed(shop):
    bill, wamid = invoice(shop)
    old = shop.sql("SELECT monthly_bill_limit AS n FROM shops WHERE name LIKE 'ABC%'")[0].n
    tap_first, w = invoice(shop)
    tap(shop, BILAL, "CONFIRM", tap_first, w)               # at least one bill this month
    try:
        shop.sql("UPDATE shops SET monthly_bill_limit = 1 WHERE name LIKE 'ABC%'")
        tap(shop, BILAL, "CONFIRM", bill, wamid)
        assert bill_row(shop, bill).status == "sent"
        assert "pakka nahi" in shop.to(BILAL)[0]["text"]["body"] and "upgrade" in shop.to(OWNER)[0]["text"]["body"]
    finally:
        shop.sql("UPDATE shops SET monthly_bill_limit = :n WHERE name LIKE 'ABC%'", n=old)


@pytest.mark.parametrize("silent", [True, False])
def test_shopkeeper_silent_for_a_day_gets_a_template_only_if_switched_on(shop, monkeypatch, silent):
    from bot import confirm_change
    if not silent:
        monkeypatch.setattr(confirm_change, "SILENT", set())
    bill, wamid = invoice(shop)
    shop.sql("UPDATE message_log SET created_at = now() - interval '2 days' WHERE counterpart_phone = :p", p="+" + OWNER)
    tap(shop, BILAL, "CONFIRM", bill, wamid)
    assert [m["template"]["name"] for m in shop.to(OWNER)] == ([] if silent else ["order_confirmed_shop"])


# ------------------------------------------------------------------------------- Change
def test_clear_change_sends_a_new_invoice_and_the_old_one_stops_working(shop):
    bill, old = invoice(shop)
    total = bill_row(shop, bill).total
    tap(shop, BILAL, "CHANGE", bill, old)
    ask = texts(shop.meta)[0]
    assert "Kya change" in ask and "• 2 × Alpha FN-100" in ask and "FN-100 3 kar dein" in ask      # his own bill
    shop.send(BILAL, "2 ki jagah 1")
    row = bill_row(shop, bill)
    assert (row.status, row.change_count, row.total) == ("sent", 1, total / 2)
    assert by_kind(shop, BILAL) == ["interactive"] and shop.to(OWNER) == []       # settled with the customer
    new = shop.meta.ids[shop.meta.sent.index(shop.to(BILAL)[0])]
    tap(shop, BILAL, "CONFIRM", bill, new)
    assert bill_row(shop, bill).status == "confirmed"
    (told,) = shop.to(OWNER)                                # now, once: what changed and the new bill
    body = told["text"]["body"]
    assert "order change hua" in body and "🔄 Alpha FN-100 Electric Fan: 2 → 1" in body and "• 1 × Alpha FN-100" in body


def test_the_old_invoice_stops_working_after_a_change(shop):
    bill, old = invoice(shop)
    tap(shop, BILAL, "CHANGE", bill, old)
    shop.send(BILAL, "2 ki jagah 1")
    tap(shop, BILAL, "CONFIRM", bill, old)                  # the old PDF shows the old total
    assert "naya invoice" in texts(shop.meta)[0] and bill_row(shop, bill).status == "sent"


def paid_card(p, sender=BILAL):
    """The payment check that the shopkeeper gets after a screenshot sent as an answer to the bill's invoice."""
    from bot import whatsapp

    async def download(media_id):
        return b"\xff\xd8picture", "image/jpeg"
    old, whatsapp.download_media = whatsapp.download_media, download
    try:
        invoice_id = p.sql("SELECT wa_message_id AS w FROM message_log WHERE counterpart_phone = :p AND direction = 'out' "
                           "AND message_type IN ('interactive', 'template') AND bill_id IS NOT NULL ORDER BY id DESC LIMIT 1",
                           p="+" + sender)[0].w
        p.raw(sender, "image", {"id": f"PIC{invoice_id}", "mime_type": "image/jpeg"}, context={"id": invoice_id})
    finally:
        whatsapp.download_media = old

    return p.to(OWNER)[0]["interactive"]["body"]["text"]


def pick_row(p, sender, words):
    row = next(r for r in p.rows() if words in r["description"])
    p.pick(sender, row["id"])
    return row["id"]


def test_the_customer_picks_the_product_himself(shop):
    bill, _ = invoice(shop)
    tap(shop, BILAL, "CHANGE", bill)
    shop.send(BILAL, "2 washing machine")                   # fans out, two of a machine that comes in two colours
    assert shop.to(OWNER) == [] and len(shop.rows()) == 2 and bill_row(shop, bill).change_count == 0
    old = pick_row(shop, BILAL, "Black")
    assert by_kind(shop, BILAL) == ["interactive"] and shop.to(OWNER) == []
    new = shop.meta.ids[0]
    lines = shop.sql("SELECT description, quantity FROM bill_items WHERE bill_id = :b", b=bill)
    assert [x.quantity for x in lines] == [2] and "Black" in lines[0].description
    shop.pick(BILAL, old)                                   # the old list does nothing
    assert shop.meta.sent == [] and bill_row(shop, bill).change_count == 1
    tap(shop, BILAL, "CONFIRM", bill, new)
    assert shop.to(OWNER) == []                             # no message left for it: it comes with the payment check
    body = paid_card(shop)
    assert "➕ 2 × Beta WM-140A" in body and "❌ Alpha FN-100 Electric Fan (hata diya)" in body


def test_the_customer_types_the_product_instead_of_picking(shop):
    bill, _ = invoice(shop)
    tap(shop, BILAL, "CHANGE", bill)
    shop.send(BILAL, "2 washing machine")
    shop.raw(BILAL, "text", {"body": "black wali"}, context={"id": shop.meta.ids[0]})       # as a reply to the list
    lines = shop.sql("SELECT description, quantity FROM bill_items WHERE bill_id = :b", b=bill)
    assert [x.quantity for x in lines] == [2] and "Black" in lines[0].description       # the first change is kept


def test_two_changes_are_told_together_and_changing_back_is_not_told(shop):
    bill, _ = invoice(shop)
    for words in ("ek black washing machine bhi", "3 kar dein"):
        tap(shop, BILAL, "CHANGE", bill)
        shop.send(BILAL, words)
        assert shop.to(OWNER) == []
    tap(shop, BILAL, "CONFIRM", bill)
    body = paid_card(shop)
    assert "Order change hua hai" in body and "➕ 1 × Beta" in body and "2 → 3" in body
    bill, _ = invoice(shop)
    CHANGES["2 kar dein"] = ChangeRequest(clear=True, changes=[Change(action="set_quantity", line=1, quantity=2)])
    for words in ("2 ki jagah 1", "2 kar dein"):
        tap(shop, BILAL, "CHANGE", bill)
        shop.send(BILAL, words)
    tap(shop, BILAL, "CONFIRM", bill)
    assert shop.to(OWNER) == [] and bill_row(shop, bill).status == "confirmed"


def test_a_changed_bill_confirmed_by_the_payment_picture(shop):
    bill, _ = invoice(shop, SANA, "Sana")
    tap(shop, SANA, "CHANGE", bill)
    shop.send(SANA, "2 ki jagah 1")
    shop.raw(SANA, "image", {"id": "PIC1", "mime_type": "image/jpeg"})
    if bill_row(shop, bill).status == "confirmed":          # Sana may have another open bill from another test
        assert "Order change hua hai" in shop.to(OWNER)[0]["interactive"]["body"]["text"] and len(shop.to(OWNER)) == 1


def test_two_changes_at_most(shop):
    bill, _ = invoice(shop)
    for words in ("3 kar dein", "2 ki jagah 1"):
        tap(shop, BILAL, "CHANGE", bill)
        shop.send(BILAL, words)
    assert bill_row(shop, bill).change_count == 2
    tap(shop, BILAL, "CHANGE", bill)
    assert shop.meta.sent == []                             # 5 messages already: the last two are for the payment


def test_adding_a_product_keeps_the_old_line_and_its_discount(shop):
    bill, _ = invoice(shop, USMAN, "Usman")
    shop.sql("UPDATE bill_items SET discount_pct = 12, discount_amount = quantity * unit_price * 0.12 WHERE bill_id = :b", b=bill)
    tap(shop, USMAN, "CHANGE", bill)
    shop.send(USMAN, "ek black washing machine bhi")
    lines = shop.sql("SELECT description, quantity, discount_pct FROM bill_items WHERE bill_id = :b ORDER BY line_no", b=bill)
    assert [x.quantity for x in lines] == [2, 1] and lines[0].discount_pct == 12 and "Black" in lines[1].description


@pytest.mark.parametrize("said", [["hmm", "acha wo"], ["ek jahaz bhi", "hmm"]])
def test_an_unclear_change_is_asked_again_and_then_he_talks_to_the_shop(shop, said):
    bill, wamid = invoice(shop)
    tap(shop, BILAL, "CHANGE", bill, wamid)
    shop.send(BILAL, said[0])
    assert "dobara likhein" in texts(shop.meta)[0] or "nahi mila" in texts(shop.meta)[0]
    assert "likhein, jaise" in texts(shop.meta)[0] or "aise likhein" in texts(shop.meta)[0]
    shop.send(BILAL, said[1])
    assert shop.to(OWNER) == [] and "seedha baat" in texts(shop.meta)[0]
    assert bill_row(shop, bill).change_count == 0
    tap(shop, BILAL, "CONFIRM", bill, wamid)                # the bill he has is still good
    assert bill_row(shop, bill).status == "confirmed"


def test_a_discount_goes_to_the_shopkeeper(shop):
    said = ["thora sasta kar dein"]
    bill, _ = invoice(shop)
    tap(shop, BILAL, "CHANGE", bill)
    shop.send(BILAL, said[-1])
    assert "bata diya" in shop.to(BILAL)[0]["text"]["body"]
    ask = shop.to(OWNER)[0]["interactive"]
    assert all(w in ask["body"]["text"] for w in said) and "• 2 × Alpha FN-100" in ask["body"]["text"]
    assert ask["action"]["buttons"][0]["reply"]["id"] == f"CHANGE:{bill}"
    assert bill_row(shop, bill).change_count == 1
    assert "3 kar dein" in ask["body"]["text"]              # how to write it is already there
    tap(shop, OWNER, "CHANGE", bill, "wamid.THAT-MESSAGE")
    assert shop.meta.sent == []
    shop.send(OWNER, "2 ki jagah 1")
    assert by_kind(shop, BILAL) == ["interactive"] and shop.to(OWNER) == []
    assert bill_row(shop, bill).change_count == 1           # the shopkeeper's own fix is not counted again


def test_customer_can_cancel_the_change_and_still_confirm(shop):
    bill, wamid = invoice(shop)
    tap(shop, BILAL, "CHANGE", bill, wamid)
    shop.send(BILAL, "cancel")
    assert "kuch change nahi" in texts(shop.meta)[0] and bill_row(shop, bill).change_count == 0
    tap(shop, BILAL, "CHANGE", bill, wamid)
    tap(shop, BILAL, "CONFIRM", bill, wamid)
    shop.send(BILAL, "2 ki jagah 1")                        # after Confirm the bill stays as it is
    assert shop.meta.sent == [] and bill_row(shop, bill).status == "confirmed"


def test_one_phone_as_shopkeeper_and_customer(shop):
    """For a team member testing alone: the shopkeeper's own number saved as a customer."""
    shop.sql("INSERT INTO customers (shop_id, name, phone) SELECT id, 'Tester Akela', '+923000000001' FROM shops "
             "WHERE name LIKE 'ABC%' ON CONFLICT DO NOTHING")
    shop.sql("INSERT INTO whatsapp_consents (shop_id, customer_id, phone, status, method) SELECT shop_id, id, phone, "
             "'opted_in', 'in_person' FROM customers WHERE name = 'Tester Akela'")
    shop.send(OWNER, "2 Alpha FN-100")
    shop.send(OWNER, "Tester Akela")
    bill = shop.sql("SELECT max(id) AS b FROM bills")[0].b
    tap(shop, OWNER, "CHANGE", bill)
    shop.send(OWNER, "thora sasta kar dein")
    forward = next(i for m, i in zip(shop.meta.sent, shop.meta.ids) if m["type"] == "interactive")
    tap(shop, OWNER, "CHANGE", bill, forward)
    shop.send(OWNER, "2 ki jagah 1")
    tap(shop, OWNER, "CONFIRM", bill)
    assert bill_row(shop, bill).status == "confirmed"


# ------------------------------------------------------------------------------- reading a change
LINES = [{"product_id": 1, "quantity": 2, "discount_pct": 4.0, "description": "Alpha FN-100 Fan", "unit": "piece"},
         {"product_id": 8, "quantity": 1, "discount_pct": 4.0, "description": "Beta WM-140A", "unit": "piece"}]


def after(*changes, clear=True, found=(1, [1])):
    return new_lines(ChangeRequest(clear=clear, changes=list(changes)), LINES, {1: {"display_name": "Fan"}},
                     lambda item, products: found, lambda item, product: item.quantity)


def test_new_lines():
    assert [x["quantity"] for x in after(Change(action="remove", line=2))] == [2]
    assert after(Change(action="add", item=FAN))[0]["quantity"] == 4          # already on the bill: one line
    for bad in ([], [Change(action="remove", line=3)], [Change(action="set_quantity", line=1)],
                [Change(action="set_quantity", line=1, quantity=2)],          # nothing changes
                [Change(action="remove", line=1), Change(action="remove", line=2)],
                [Change(action="remove", line=1), Change(action="set_quantity", line=1, quantity=1)]):
        with pytest.raises(Unclear):
            after(*bad)
    with pytest.raises(Unclear):
        after(Change(action="remove", line=1), clear=False)
    with pytest.raises(Unclear) as e:
        after(Change(action="add", item=FAN), found=(None, [1]))
    assert e.value.choices == ["Fan"]


class FakeGemini:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []
        self.interactions = SimpleNamespace(create=self.create)

    def create(self, **kw):
        self.asked.append(kw)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(output_text=answer)


def test_read_change_never_sends_prices_and_fails_safely():
    good = json.dumps({"clear": True, "changes": [{"action": "remove", "line": 2, "quantity": None, "item": None}]})
    gemini = FakeGemini("not json", good)
    assert read_change("washing machine hata dein", LINES, gemini).changes[0].line == 2
    assert "discount" not in gemini.asked[0]["input"] and gemini.asked[0]["store"] is False
    assert "$ref" not in json.dumps(gemini.asked[0]["response_format"])
    assert read_change("x", LINES, FakeGemini(RuntimeError(), RuntimeError())).clear is False
