"""Tests for bot/limits.py: however much people play with the bot, a bill never costs more than 7 messages.
Run from the repo root:   py -m pytest bot/tests"""
import random

import pytest

from bot import limits
from bot.messages import SETTINGS
from bot.tests.test_confirm_change import bill_row, invoice, shop, tap  # noqa: F401
from bot.tests.test_order_flow import BILAL, OWNER, SANA, phone  # noqa: F401
from bot.tests.test_payment_check import confirmed, pay, payment, picture  # noqa: F401
from bot.tests.test_webhook import texts

MOST = SETTINGS["MAX_MESSAGES_PER_BILL"]


def sent(p, bill):
    with p.engine.begin() as conn:
        return limits.used(conn, bill)


def newest(p, bill):
    return p.sql("SELECT wa_message_id AS w FROM message_log WHERE bill_id = :b AND counterpart_phone = :p AND direction = 'out' "
                 "AND message_type IN ('interactive', 'template') ORDER BY id DESC LIMIT 1", b=bill, p="+" + BILAL)[0].w


def pay_it(p, bill):
    picture(p, BILAL, context={"id": newest(p, bill)})
    tap(p, OWNER, "PAID", payment(p, bill).id)
    assert payment(p, bill).status == "confirmed"


def test_the_shortest_order_is_4_messages(pay):  # noqa: F811
    bill = confirmed(pay)
    pay_it(pay, bill)
    assert sent(pay, bill) == 4


def test_no_confirm_tap_is_4_too(pay):  # noqa: F811
    bill, _ = invoice(pay)
    pay_it(pay, bill)                                       # the screenshot confirms it
    assert sent(pay, bill) == 4 and bill_row(pay, bill).status == "confirmed"


def test_one_change_and_two_changes_are_7_at_most(pay):  # noqa: F811
    for changes, expected in ((["2 ki jagah 1"], 7), (["3 kar dein", "2 ki jagah 1"], 7)):
        bill, _ = invoice(pay)
        for words in changes:
            tap(pay, BILAL, "CHANGE", bill)
            pay.send(BILAL, words)
        tap(pay, BILAL, "CONFIRM", bill, newest(pay, bill))
        assert bill_row(pay, bill).status == "confirmed"
        pay_it(pay, bill)
        assert sent(pay, bill) == expected


def test_tapping_again_and_again_stops_answering(pay):  # noqa: F811
    bill, wamid = invoice(pay)
    for _ in range(12):
        tap(pay, BILAL, "CONFIRM", bill, wamid)
        tap(pay, BILAL, "CHANGE", bill, wamid)
    assert sent(pay, bill) <= MOST - 2                      # the payment check and the receipt still fit
    pay_it(pay, bill)
    assert sent(pay, bill) <= MOST


def test_change_and_cancel_again_and_again(pay):  # noqa: F811
    bill, wamid = invoice(pay)
    for _ in range(8):
        tap(pay, BILAL, "CHANGE", bill, wamid)
        pay.send(BILAL, "cancel")
    tap(pay, BILAL, "CONFIRM", bill, wamid)
    assert bill_row(pay, bill).status == "confirmed"
    pay_it(pay, bill)
    assert sent(pay, bill) <= MOST


def test_not_paid_again_and_again(pay):  # noqa: F811
    bill = confirmed(pay)
    for _ in range(6):
        picture(pay, BILAL, context={"id": newest(pay, bill)})
        if payment(pay, bill).status == "pending_check":
            tap(pay, OWNER, "NOT_PAID", payment(pay, bill).id)
    assert sent(pay, bill) <= MOST


def test_an_unclear_order_is_dropped_after_4_questions(pay):  # noqa: F811
    pay.send(OWNER, "bilal ko 1 jahaz")
    for _ in range(3):
        pay.send(OWNER, "1 jahaz")
        assert "likhein, jaise" in texts(pay.meta)[0]
    pay.send(OWNER, "1 jahaz")
    assert "order chhor diya" in texts(pay.meta)[0] and "Bilal ke liye 2" in texts(pay.meta)[0]
    pay.send(OWNER, "Bilal bhai 2 Alpha FN-100")            # the next order is fine
    assert len(pay.to(BILAL)) == 1


@pytest.mark.parametrize("yes", ["haan", "Confirm", "ji", "yes", "ہاں"])
def test_typing_yes_confirms(pay, yes):  # noqa: F811
    bill, _ = invoice(pay)
    pay.send(BILAL, yes)
    assert bill_row(pay, bill).status == "confirmed" and "confirm" in texts(pay.meta)[0]
    pay.send(BILAL, yes)                                    # nothing waits any more
    assert pay.meta.sent == []


@pytest.mark.parametrize("no", ["nahi", "na", "change"])
def test_typing_no_asks_what_to_change(pay, no):  # noqa: F811
    bill, _ = invoice(pay)
    pay.send(BILAL, no)
    assert "Kya change" in texts(pay.meta)[0] and bill_row(pay, bill).status == "sent"
    pay.send(BILAL, "nahi")                                 # nothing to change after all
    assert "kuch change nahi" in texts(pay.meta)[0]


def test_yes_after_change_confirms_and_two_invoices_are_never_guessed(pay):  # noqa: F811
    bill, _ = invoice(pay)
    tap(pay, BILAL, "CHANGE", bill)
    pay.send(BILAL, "haan")
    assert bill_row(pay, bill).status == "confirmed"
    first, second = invoice(pay)[0], invoice(pay)[0]
    pay.send(BILAL, "haan")
    assert pay.meta.sent == [] and {bill_row(pay, b).status for b in (first, second)} == {"sent"}


def test_customers_messages_belong_to_the_shop(pay):  # noqa: F811
    bill = confirmed(pay)
    assert pay.sql("SELECT count(*) AS n FROM message_log WHERE bill_id = :b AND shop_id IS NULL", b=bill)[0].n == 0


def test_the_day_limit(pay, monkeypatch):  # noqa: F811
    with pay.engine.begin() as conn:
        now = SETTINGS["DAY_SHOPKEEPER"] - limits.day_left(conn, "+" + OWNER, "shopkeeper")
    monkeypatch.setitem(SETTINGS, "DAY_SHOPKEEPER", now + 2)
    pay.send(OWNER, "help")
    assert "madad" in texts(pay.meta)[0]
    pay.send(OWNER, "help")
    assert "poore ho gaye" in texts(pay.meta)[0]
    pay.send(OWNER, "help")
    assert pay.meta.sent == []
    pay.send(OWNER, "Bilal bhai 2 Alpha FN-100")            # a clear order always works
    assert len(pay.to(BILAL)) == 1


@pytest.mark.parametrize("seed", range(40))
def test_people_who_play_with_the_bot(pay, seed):  # noqa: F811
    """60 random taps and messages from the customer and the shopkeeper. Never an error message, never over 7."""
    r = random.Random(seed)
    if r.random() < .5:
        bill, _ = invoice(pay)
    else:                                                   # an order that needed questions
        pay.send(OWNER, "1 Beta 140A", forwarded=True)
        pay.send(OWNER, r.choice(["demo", "Bilal"]))
        rows = pay.rows()
        if any(x["id"].startswith("CUSTOMER") for x in rows):
            pay.pick(OWNER, next(x["id"] for x in rows if x["title"].startswith("Bilal")))
        pay.pick(OWNER, pay.rows()[0]["id"])
        bill = pay.sql("SELECT max(id) AS b FROM bills")[0].b
    invoices, lists, checks = [newest(pay, bill)], [], []
    words = ["2 ki jagah 1", "3 kar dein", "2 washing machine", "black wali", "ek jahaz bhi", "thora sasta kar dein", "hmm",
             "cancel", "haan", "nahi", "confirm", "change", "salam"]
    for _ in range(60):
        do = r.choice(["confirm", "change", "say", "say", "say", "pick", "picture", "paid", "fix", "fixsay", "contact", "voice"])
        if do in ("confirm", "change"):
            tap(pay, BILAL, do.upper(), bill, r.choice(invoices + [None]))
        elif do == "say":
            pay.send(BILAL, r.choice(words))
        elif do == "pick" and lists:
            pay.pick(BILAL, r.choice(lists))
        elif do == "picture":
            picture(pay, BILAL)
            checks += [x.id for x in pay.sql("SELECT id FROM payments WHERE bill_id = :b", b=bill)]
        elif do == "paid" and checks:
            tap(pay, OWNER, r.choice(["PAID", "NOT_PAID", "NOT_PAID"]), r.choice(checks))
        elif do == "fix":
            tap(pay, OWNER, "CHANGE", bill, "wamid.THAT-MESSAGE")
        elif do == "fixsay" and pay.sql("SELECT state FROM bot_sessions WHERE phone = :p", p="+" + OWNER)[0].state == "waiting_change_fix":
            pay.send(OWNER, r.choice(words))
        elif do == "contact":
            pay.raw(BILAL, "location", {"latitude": 1, "longitude": 1})
        assert not any("masla" in t for t in texts(pay.meta)), do
        for m in pay.meta.sent:
            for part in (m.get("interactive") or {}).get("action", {}).get("sections", []):
                lists += [x["id"] for x in part["rows"]]
        invoices = list({*invoices, newest(pay, bill)})
        assert sent(pay, bill) <= MOST, (seed, do)


@pytest.mark.parametrize("seed", range(25))
def test_a_shopkeeper_who_plays_with_the_bot(pay, seed):  # noqa: F811
    """60 random messages from the shopkeeper before a bill: never an error message, never over 5 for one order."""
    r = random.Random(seed)
    words = ["2 Alpha FN-100", "1 Beta 140A", "1 jahaz", "bilal ko 1 jahaz", "Bilal bhai 2 Alpha FN-100", "9 Alpha FN-100",
             "Bilal", "demo", "Zubair", "haan", "nahi", "cancel", "help", "hmm", "ok"]
    picks = []
    for _ in range(60):
        do = r.choice(["say", "say", "say", "forward", "pick", "contact", "picture", "sticker"])
        if do in ("say", "forward"):
            pay.send(OWNER, r.choice(words), forwarded=do == "forward")
        elif do == "pick" and picks:
            pay.pick(OWNER, r.choice(picks[-8:]))
        elif do == "contact":
            pay.raw(OWNER, "contacts", [{"name": {"formatted_name": "Rizwan"}, "phones": [{"phone": "0300-9990088"}]}])
        elif do == "picture":
            pay.raw(OWNER, "image", {"id": f"X{seed}-{r.random()}", "mime_type": "image/jpeg"})
        elif do == "sticker":
            pay.raw(OWNER, "sticker", {"id": "S"})
        assert not any("masla" in t for t in texts(pay.meta)), do
        for m in pay.meta.sent:
            for part in (m.get("interactive") or {}).get("action", {}).get("sections", []):
                picks += [x["id"] for x in part["rows"]]
    for row in pay.sql("SELECT bill_id, count(*) AS n FROM message_log WHERE direction = 'out' AND bill_id IS NOT NULL "
                       "GROUP BY bill_id"):
        assert row.n <= MOST


def test_the_standee_order_for_a_new_customer(pay):  # noqa: F811
    """Not saved yet, two items to pick, no stock: the bill goes, he confirms and gets an answer, and it stays under 7."""
    from bot.tests import test_order_flow as flow
    flow.PARSER["1 washing machine aur 1 fan"] = flow.order(flow.WASHER, flow.WASHER.model_copy(update={"text": "1 fan"}))
    pay.sql("""INSERT INTO stock_movements (shop_id, product_id, movement_type, quantity_change, reason)
               SELECT p.shop_id, p.id, 'adjustment', -2 - p.stock_qty, 'Bot tests' FROM products p JOIN shops s ON s.id = p.shop_id
               WHERE s.name LIKE 'ABC%' AND p.model = 'WM-140A' AND p.stock_qty <> -2""")
    new, total = "923009990022", 0
    pay.send(OWNER, "1 washing machine aur 1 fan", forwarded=True)
    pay.send(OWNER, "Tariq")
    assert "Haan" not in texts(pay.meta)[0]
    pay.raw(OWNER, "contacts", [{"name": {"formatted_name": "Tariq CE"}, "phones": [{"wa_id": new}]}])
    assert len(pay.meta.sent) == 1 and pay.rows()[0]["id"].startswith("ITEM")       # no question about permission
    pay.pick(OWNER, pay.rows()[0]["id"])
    pay.pick(OWNER, pay.rows()[0]["id"])
    assert [m["to"] for m in pay.meta.sent] == [new]
    bill = pay.sql("SELECT max(id) AS b FROM bills")[0].b
    tap(pay, new, "CONFIRM", bill)
    assert "confirm" in pay.to(new)[0]["text"]["body"] and sent(pay, bill) == 5
