"""Tests for ai/chat_commands.py on the demo shop's real database (PostgreSQL). Nothing is kept: every test
is rolled back. Without a database, or without the backend and bot folders, only the number test runs."""

import pytest

from ai.chat_commands import MORE_ITEMS, NAME_MISSING, answer, bill_number, command
from ai.parser_schema import OrderItem, ParsedMessage

try:
    from backend.tests.conftest import client  # noqa: F401  (makes a fresh demo database)
except ImportError:
    @pytest.fixture
    def client():
        pytest.skip("the backend is not in this checkout")

BILAL, USMAN, SANA = "+923000000101", "+923000000102", "+923000000103"


@pytest.mark.parametrize("words, number", [
    ("bill 12 deliver ho gaya", 12), ("Bill no. 7 deliver", 7), ("#3 deliver", 3), ("invoice number 15 delivered", 15),
    ("بل نمبر ۱۲ ڈیلیور", 12), ("Kamran ka order deliver", None), ("Kamran ke 2 AC deliver ho gaye", None),
])
def test_bill_number(words, number):
    assert bill_number(words) == number


@pytest.mark.parametrize("intent, words, is_command", [
    ("khata_query", "Kamran ka khata", "khata_query"), ("stock_query", "fridge ka stock", "stock_query"),
    ("mark_delivered", "Kamran ka order deliver", "mark_delivered"),
    ("unknown", "bill 12 deliver", "mark_delivered"),              # no name, so the parser can miss it
    ("unknown", "bill 12 ka kya hua", None), ("unknown", "shukriya", None), ("order", "2 AC", None),
    ("mark_delivered", "Kamran ka order deliver nahi hua", None),
    ("mark_delivered", "Kamran ka order kab deliver hoga", None),
    ("unknown", "bill 12 deliver hua?", None), ("mark_delivered", "کامران کا آرڈر ڈیلیور نہیں ہوا", None),
])
def test_command(intent, words, is_command):
    assert command(ParsedMessage(intent=intent), words) == is_command


class Shop:
    def __init__(self, conn):
        from backend.app.demo_bills import _ids
        self.conn = conn
        self.user, self.customers, self.products = _ids(conn)

    def sql(self, q, **p):
        from sqlalchemy import text
        return self.conn.execute(text(q), p)

    def bill(self, phone, model="FN-100", quantity=1, confirm=True):
        from backend.app.demo_bills import _bill
        from backend.app.routers.bills import confirm_bill, send_bill
        b = _bill(self.conn, self.user, order_text="test", typed=None, customer_id=self.customers[phone],
                  items=[{"product_id": self.products[model], "text": "test", "quantity": quantity,
                          "needs_review": False}])
        send_bill(b["id"], self.user, self.conn)
        return confirm_bill(b["id"], self.user, self.conn)["bill_no"] if confirm else None

    def delivered(self, bill_no):
        return self.sql("SELECT delivered_at FROM bills WHERE shop_id = :s AND bill_no = :n",
                        s=self.user.shop_id, n=bill_no).scalar_one() is not None

    def add_customer(self, name, area):
        self.sql("INSERT INTO customers (shop_id, name, phone, area) VALUES (:s, :n, '+923009998877', :a)",
                 s=self.user.shop_id, n=name, a=area)
        self.customers["+923009998877"] = self.sql("SELECT id FROM customers WHERE phone = '+923009998877'").scalar_one()

    def ask(self, intent, words="", name=None, items=()):
        return answer(self.conn, self.user, ParsedMessage(intent=intent, customer_name=name, items=list(items)), words)


@pytest.fixture
def shop(client):  # noqa: F811
    pytest.importorskip("bot.messages")
    from backend.app.db import engine
    with engine.connect() as conn:
        outer = conn.begin()
        s = Shop(conn)
        # Start clean: earlier tests may have left bills waiting for delivery.
        s.sql("UPDATE bills SET delivered_at = now() WHERE status = 'confirmed' AND delivered_at IS NULL")
        yield s
        outer.rollback()


def test_khata_shows_balance_and_last_bill(shop):
    before = shop.sql("SELECT balance FROM customer_balances WHERE customer_id = :c", c=shop.customers[USMAN]).scalar_one()
    no = shop.bill(USMAN)
    owed = shop.sql("SELECT balance FROM customer_balances WHERE customer_id = :c", c=shop.customers[USMAN]).scalar_one()
    assert owed > before
    reply = shop.ask("khata_query", name="Usman")
    assert f"Rs {owed:,.0f}" in reply and f"#{no}" in reply and "Usman" in reply


def test_khata_clear_unknown_and_missing_name(shop):
    shop.add_customer("Naveed Akram", "Lahore")
    assert "koi baqi nahi" in shop.ask("khata_query", name="Naveed Akram")
    assert "Zubair" in shop.ask("khata_query", name="Zubair") and "save nahi" in shop.ask("khata_query", name="Zubair")
    assert shop.ask("khata_query") == NAME_MISSING


def test_khata_of_two_fitting_customers_shows_both(shop):
    shop.add_customer("Bilal Hussain", "Township")
    lines = shop.ask("khata_query", name="Bilal").splitlines()
    assert len(lines) == 2 and any("Bilal Hussain (Township)" in line for line in lines)


def test_stock_counted_not_counted_and_unknown(shop):
    p = shop.sql("SELECT display_name, stock_qty, unit FROM products WHERE id = :i", i=shop.products["FN-100"]).first()
    fan = OrderItem(text="Alpha FN-100", item="fan", brand="Alpha", model="FN-100")
    assert shop.ask("stock_query", items=[fan]) == f"{p.display_name}: stock {p.stock_qty} {p.unit}."
    shop.sql("INSERT INTO products (shop_id, category_id, display_name, model, retail_price) SELECT shop_id, category_id, "
             "'Test Pankha ZZ-777', 'ZZ-777', 100 FROM products WHERE id = :i", i=shop.products["FN-100"])
    assert "count nahi hua" in shop.ask("stock_query", items=[OrderItem(text="ZZ-777", item="fan", model="ZZ-777")])
    assert "koi item nahi mila" in shop.ask("stock_query", items=[OrderItem(text="jahaz", item="jahaz")])
    assert "koi item nahi mila" in shop.ask("stock_query", words="stock batao")


def test_stock_of_several_items_lists_them(shop):
    shop.sql("INSERT INTO products (shop_id, category_id, display_name, model, retail_price) SELECT shop_id, category_id, "
             "'Zeta Fan ZT-' || n, 'ZT-' || n, 100 FROM products, generate_series(101, 115) n WHERE id = :i",
             i=shop.products["FN-100"])
    reply = shop.ask("stock_query", items=[OrderItem(text="Zeta fan", item="fan", details=["Zeta"])])
    assert reply.count("Zeta Fan ZT-") > 1 and reply.endswith(MORE_ITEMS)


def test_deliver_marks_the_only_waiting_bill(shop):
    no = shop.bill(USMAN)
    assert not shop.delivered(no)
    reply = shop.ask("mark_delivered", "Usman ka order deliver", name="Usman")
    assert f"#{no}" in reply and "delivered mark" in reply and shop.delivered(no)
    assert "deliver hona baqi" in shop.ask("mark_delivered", "Usman ka order deliver", name="Usman")
    assert "pehle hi delivered" in shop.ask("mark_delivered", f"bill {no} deliver")


def test_deliver_asks_when_two_bills_wait_then_takes_the_number(shop):
    first, second = shop.bill(USMAN), shop.bill(USMAN)
    reply = shop.ask("mark_delivered", "Usman ka order deliver", name="Usman")
    assert f"#{first}" in reply and f"#{second}" in reply and "Kaunsa" in reply
    assert not shop.delivered(first) and not shop.delivered(second)
    shop.ask("mark_delivered", f"bill {first} deliver")
    assert shop.delivered(first) and not shop.delivered(second)


def test_deliver_never_guesses_between_two_customers(shop):
    shop.add_customer("Bilal Hussain", "Township")
    no = shop.bill(BILAL)
    reply = shop.ask("mark_delivered", "Bilal ka order deliver", name="Bilal")
    assert f"#{no}" in reply and "Kaunsa" in reply and not shop.delivered(no)


def test_deliver_unconfirmed_cancelled_and_unknown(shop):
    shop.bill(SANA, confirm=False)
    assert "deliver hona baqi" in shop.ask("mark_delivered", "Sana ka order deliver", name="Sana")
    no = shop.bill(USMAN)
    shop.sql("UPDATE bills SET status = 'cancelled', cancelled_at = now() WHERE shop_id = :s AND bill_no = :n",
             s=shop.user.shop_id, n=no)
    assert "cancel ho chuka" in shop.ask("mark_delivered", f"bill {no} deliver")
    assert "koi bill nahi mila" in shop.ask("mark_delivered", "bill 99999 deliver")


def test_other_shops_are_never_touched(shop):
    from dataclasses import replace
    no = shop.bill(USMAN)
    other = shop.sql("SELECT id FROM shops WHERE id <> :s ORDER BY id LIMIT 1", s=shop.user.shop_id).scalar_one()
    try:
        shop.user = replace(shop.user, shop_id=other)
    except TypeError:
        shop.user = shop.user.model_copy(update={"shop_id": other})
    shop.ask("mark_delivered", f"bill {no} deliver")
    assert "save nahi" in shop.ask("khata_query", name="Usman Raza") or "baqi nahi" in shop.ask("khata_query", name="Usman")
    assert shop.sql("SELECT count(*) FROM bills WHERE bill_no = :n AND delivered_at IS NULL AND shop_id <> :o",
                    n=no, o=other).scalar_one() >= 1
