"""Tests for bot/payment_check.py: screenshot, Paid and Not paid. Real: Ali's payments and khata. Fake: WhatsApp.
Run from the repo root:   py -m pytest bot/tests"""
import pytest

from bot.tests.test_confirm_change import bill_row, invoice, khata, shop, tap  # noqa: F401
from bot.tests.test_order_flow import BILAL, OWNER, SANA, USMAN, phone  # noqa: F401
from bot.tests.test_webhook import texts

N = iter(range(1, 1000))


@pytest.fixture
def pay(shop, monkeypatch):  # noqa: F811
    from bot import whatsapp

    async def download(media_id):
        return b"\xff\xd8picture", "image/jpeg"
    monkeypatch.setattr(whatsapp, "download_media", download)
    # Earlier tests leave bills behind: close them, so each test starts with nothing to pay.
    shop.sql("UPDATE bills SET status = 'expired' WHERE status = 'sent'")
    shop.sql("INSERT INTO payments (shop_id, bill_id, amount, method) SELECT b.shop_id, b.id, ps.due, 'cash' FROM bills b "
             "JOIN bill_payment_status ps ON ps.bill_id = b.id JOIN customers c ON c.id = b.customer_id "
             "WHERE b.status = 'confirmed' AND ps.due > 0 AND c.phone IN (:a, :b, :c, :d)",
             a="+" + BILAL, b="+" + SANA, c="+" + USMAN, d="+" + OWNER)
    return shop


def picture(p, sender, **more):
    p.raw(sender, "image", {"id": f"MEDIA-IN-{next(N)}", "mime_type": "image/jpeg"}, **more)


def confirmed(p):
    bill, wamid = invoice(p)
    tap(p, BILAL, "CONFIRM", bill, wamid)
    return bill


def payment(p, bill):
    return p.sql("SELECT id, status, amount FROM payments WHERE bill_id = :b ORDER BY id DESC LIMIT 1", b=bill)[0]


def test_screenshot_then_paid(pay):
    bill = confirmed(pay)
    owed, total = khata(pay, BILAL), float(bill_row(pay, bill).total)
    picture(pay, BILAL)
    (check,) = pay.meta.sent                                # the customer gets no "got it": saves money
    row = payment(pay, bill)
    assert check["to"] == OWNER and check["interactive"]["header"]["type"] == "image"
    assert [b["reply"]["id"] for b in check["interactive"]["action"]["buttons"]] == [f"PAID:{row.id}", f"NOT_PAID:{row.id}"]
    assert f"{total:,.0f}" in check["interactive"]["body"]["text"] and "{{" not in check["interactive"]["body"]["text"]
    assert row.status == "pending_check" and khata(pay, BILAL) == owed          # nothing changes before Paid
    picture(pay, BILAL)
    assert "pehle hi" in texts(pay.meta)[0] and pay.to(OWNER) == []
    tap(pay, OWNER, "PAID", row.id)
    assert payment(pay, bill).status == "confirmed" and khata(pay, BILAL) == owed - total
    assert "Payment mil gayi" in pay.to(BILAL)[0]["text"]["body"] and "deliver kar dein" in pay.to(OWNER)[0]["text"]["body"]
    for again in ("PAID", "NOT_PAID"):
        tap(pay, OWNER, again, row.id)
        assert len(pay.meta.sent) == 1 and "pehle hi check" in texts(pay.meta)[0]
    assert khata(pay, BILAL) == owed - total


def test_not_paid_then_a_new_screenshot(pay):
    bill = confirmed(pay)
    owed = khata(pay, BILAL)
    picture(pay, BILAL)
    tap(pay, OWNER, "NOT_PAID", payment(pay, bill).id)
    assert "abhi nahi mili" in pay.to(BILAL)[0]["text"]["body"] and "bata diya" in pay.to(OWNER)[0]["text"]["body"]
    assert khata(pay, BILAL) == owed
    picture(pay, BILAL)
    assert len(pay.to(OWNER)) == 1 and payment(pay, bill).status == "pending_check"


def test_only_that_shops_keeper_can_say_paid(pay):
    bill = confirmed(pay)
    picture(pay, BILAL)
    row = payment(pay, bill)
    for sender in (BILAL, SANA, "923000000002", "923009990077"):
        tap(pay, sender, "PAID", row.id)
        assert pay.meta.sent == [] and payment(pay, bill).status == "pending_check"


def test_screenshot_before_confirm_also_confirms(pay):
    bill, _ = invoice(pay)
    picture(pay, BILAL)
    row = bill_row(pay, bill)
    assert row.status == "confirmed" and f"#{row.bill_no}" in pay.to(BILAL)[0]["text"]["body"]
    assert len(pay.to(OWNER)) == 1


def test_two_bills_are_asked_or_picked_by_replying(pay):
    first, second = confirmed(pay), confirmed(pay)
    picture(pay, BILAL)
    assert pay.to(OWNER) == [] and len(pay.rows()) == 2
    old = pay.rows()
    picture(pay, BILAL)
    pay.pick(BILAL, old[0]["id"])                           # the list of the earlier picture
    assert pay.meta.sent == []
    picture(pay, BILAL)
    row = next(r for r in pay.rows() if r["id"].startswith(f"BILL:{first}:"))
    pay.pick(SANA, row["id"])
    assert pay.meta.sent == []
    pay.pick(BILAL, row["id"])
    assert len(pay.to(OWNER)) == 1 and payment(pay, first).status == "pending_check"
    invoice_id = pay.sql("SELECT wa_message_id AS w FROM message_log WHERE bill_id = :b AND counterpart_phone = :p "
                         "ORDER BY id LIMIT 1", b=second, p="+" + BILAL)[0].w
    picture(pay, BILAL, context={"id": invoice_id})
    assert len(pay.to(OWNER)) == 1 and payment(pay, second).status == "pending_check"


def test_no_unpaid_bill(pay):
    pay.send(OWNER, "help")
    picture(pay, SANA)
    (passed_on,) = pay.to(OWNER)
    assert passed_on["type"] == "image" and "unpaid bill nahi" in passed_on["image"]["caption"]
    assert "bhej diya" in pay.to(SANA)[0]["text"]["body"]
    pay.sql("UPDATE message_log SET created_at = now() - interval '2 days' WHERE counterpart_phone = :p", p="+" + OWNER)
    picture(pay, SANA)
    assert pay.to(OWNER) == [] and "seedha rabta" in texts(pay.meta)[0]


def test_pdf_receipt_is_asked_again_as_photo(pay):
    confirmed(pay)
    pay.raw(BILAL, "document", {"id": "DOC1", "mime_type": "application/pdf", "filename": "receipt.pdf"})
    assert "photo ki tarah" in texts(pay.meta)[0] and len(pay.meta.sent) == 1


def test_a_picture_sent_as_a_file_works(pay):
    bill = confirmed(pay)
    pay.raw(BILAL, "document", {"id": "DOC2", "mime_type": "image/png", "filename": "pay.png"})
    assert payment(pay, bill).status == "pending_check"


def test_templates_when_somebody_was_silent_for_a_day(pay):
    bill = confirmed(pay)
    pay.sql("UPDATE message_log SET created_at = now() - interval '2 days' WHERE counterpart_phone = :p", p="+" + OWNER)
    picture(pay, BILAL)
    template = pay.to(OWNER)[0]["template"]
    assert template["name"] == "payment_check" and template["components"][0]["parameters"][0]["type"] == "image"
    pay.sql("UPDATE message_log SET created_at = now() - interval '2 days' WHERE counterpart_phone = :p", p="+" + BILAL)
    tap(pay, OWNER, "PAID", payment(pay, bill).id)
    assert pay.to(BILAL)[0]["template"]["name"] == "payment_received"


def test_not_paid_when_the_customer_cannot_be_told(pay):
    bill = confirmed(pay)
    picture(pay, BILAL)
    pay.send(BILAL, "STOP")
    tap(pay, OWNER, "NOT_PAID", payment(pay, bill).id)
    assert pay.to(BILAL) == [] and "khud bata dein" in texts(pay.meta)[0]


def test_shopkeeper_not_reached_so_the_customer_can_send_again(pay):
    bill = confirmed(pay)
    pay.meta.fail_to = OWNER
    picture(pay, BILAL)
    assert "dobara koshish" in pay.to(BILAL)[0]["text"]["body"]
    assert pay.sql("SELECT 1 FROM payments WHERE bill_id = :b", b=bill) == []
    pay.meta.fail_to = None
    picture(pay, BILAL)
    assert payment(pay, bill).status == "pending_check"


def test_cash_or_cancel_after_the_screenshot(pay):
    bill = confirmed(pay)
    picture(pay, BILAL)
    row = payment(pay, bill)
    pay.sql("INSERT INTO payments (shop_id, bill_id, amount, method) SELECT shop_id, id, 100, 'cash' FROM bills WHERE id = :b", b=bill)
    tap(pay, OWNER, "PAID", row.id)
    assert "aur paise" in texts(pay.meta)[0] and pay.to(BILAL) == []
    assert pay.sql("SELECT status FROM payments WHERE id = :p", p=row.id)[0].status == "pending_check"


def test_shopkeepers_own_picture_is_not_a_payment(pay):
    picture(pay, OWNER)
    assert "tasveer se order" in texts(pay.meta)[0]
