"""
ai/chat_commands.py - answers the shopkeeper's commands: "Kamran ka khata", "TCL 55P7L ka stock",
"Kamran ka order deliver" and "bill 12 deliver".

    from ai.chat_commands import answer
    reply = answer(conn, user, parsed, words)     # the text to send back, or None if it is not a command

    conn     an open database transaction
    user     the shopkeeper (CurrentUser); only his own shop is read or changed
    parsed   the parser's answer, words = the message itself (for a bill number)

khata and stock only read. Deliver changes a bill, so it is done only when exactly one confirmed bill
fits. If two customers or two bills fit, the bills are listed and the shopkeeper writes the number.
Not for forwarded messages: those are a customer's words, not the shopkeeper's command.
"""

import re

from sqlalchemy import text

from ai.customer_finder import find_customer
from ai.product_matcher import MAX_CHOICES, Product, match_item

MAX_BILLS = 10       # most bills to list when asking which one was delivered

BILL_NUMBER = re.compile(r"(?:\bbill\b|\binvoice\b|بل)\s*(?:no|number|num|نمبر)?\s*[.:#]*\s*(\d{1,9})\b|#\s*(\d{1,9})\b",
                         re.IGNORECASE)

DELIVER = re.compile(r"\bdeliver(?:ed|y)?\b|ڈیلیور", re.IGNORECASE)
# "deliver nahi hua", "kab deliver hoga?": not a report that it was delivered.
NOT_DELIVERED = re.compile(r"\b(?:nahi|nahin|nai|not|kab|kya|when|mat|cancel)\b|n't\b|نہیں|کب|کیا|[?؟]", re.IGNORECASE)

# Replies that bot/messages.py does not have.
NAME_MISSING = "Customer ka naam bhi likhein. Misaal: 'Kamran ka khata' ya 'Kamran ka order deliver'."
KHATA_NO_BILL = "{customer} ka baqi: Rs {balance}."
MORE_ITEMS = "Aur bhi milte julte item hain. Poora model likhein to sirf us ka stock bata dunga."
NOTHING_TO_DELIVER = "{customer} ka koi confirmed order nahi jo deliver hona baqi ho."
WHICH_BILL = "Kaunsa bill deliver hua? Number likh dein, jaise: bill {example} deliver"


def command(parsed, words: str) -> str | None:
    """khata_query, stock_query, mark_delivered or None."""
    intent = getattr(parsed.intent, "value", parsed.intent)
    if intent == "unknown" and bill_number(words) is not None and DELIVER.search(words):
        intent = "mark_delivered"                     # "bill 12 deliver" has no name, so the parser can miss it
    if intent == "mark_delivered" and NOT_DELIVERED.search(words):
        return None
    return intent if intent in ("khata_query", "stock_query", "mark_delivered") else None


def answer(conn, user, parsed, words: str) -> str | None:
    intent = command(parsed, words)
    if intent == "khata_query":
        return _khata(conn, user, parsed.customer_name)
    if intent == "stock_query":
        return _stock(conn, user, parsed.items, words)
    if intent == "mark_delivered":
        return _deliver(conn, user, parsed.customer_name, words)
    return None


def bill_number(words: str) -> int | None:
    """'bill 12 deliver', 'bill no. 12' or '#12' -> 12. A number without such a word is not a bill number."""
    digits = words.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    found = BILL_NUMBER.search(digits)
    return int(found[1] or found[2]) if found else None


def _customers(conn, user, name: str) -> list:
    """The saved customers that fit the name: none, one, or several to choose from."""
    rows = [dict(r) for r in conn.execute(text(
        "SELECT id, name, business_name, area FROM customers WHERE shop_id = :s AND is_active ORDER BY id"),
        {"s": user.shop_id}).mappings()]
    result = find_customer(name, rows)
    return [c for c in result.choices if result.status == "ask" or c.id == result.customer_id]


# ------------------------------------------------------------------------------- "Kamran ka khata"
def _khata(conn, user, name: str | None) -> str:
    from bot.messages import fit, msg, rs
    if not name:
        return NAME_MISSING
    people = _customers(conn, user, name)
    if not people:
        return msg("CUSTOMER_NOT_FOUND", name=fit(name, 60))
    lines = []
    for c in people:                                  # two customers fit: the balance of each
        balance = conn.execute(text("SELECT balance FROM customer_balances WHERE shop_id = :s AND customer_id = :c"),
                               {"s": user.shop_id, "c": c.id}).scalar_one()
        who = c.label() if len(people) > 1 else c.name
        if balance <= 0:
            lines.append(msg("KHATA_CLEAR", customer=who))
            continue
        last = conn.execute(text("""
            SELECT bill_no, to_char(confirmed_at AT TIME ZONE 'Asia/Karachi', 'FMDD Mon') AS day FROM bills
            WHERE shop_id = :s AND customer_id = :c AND status = 'confirmed' ORDER BY confirmed_at DESC, id DESC LIMIT 1"""),
            {"s": user.shop_id, "c": c.id}).first()
        lines.append(msg("KHATA_REPLY", customer=who, balance=rs(float(balance)), bill_no=last.bill_no, date=last.day)
                     if last else KHATA_NO_BILL.format(customer=who, balance=rs(float(balance))))
    return "\n".join(lines)


# ------------------------------------------------------------------------------- "TCL 55P7L ka stock"
def _stock(conn, user, items: list, words: str) -> str:
    from bot.messages import fit, msg
    from bot.order_flow import shop_products
    if not items:
        return msg("ITEM_NOT_FOUND", text=fit(words, 60))
    products = [Product.from_row(p) for p in shop_products(conn, user.shop_id).values()]
    lines = []
    for item in items:
        result = match_item(item, products)
        if result.status == "not_found":
            lines.append(msg("ITEM_NOT_FOUND", text=fit(item.text, 60)))
            continue
        stock = {r.id: r for r in conn.execute(text(
            "SELECT id, display_name, stock_qty, unit FROM products WHERE shop_id = :s AND id = ANY(:ids)"),
            {"s": user.shop_id, "ids": [p.id for p in result.choices]})}
        for p in result.choices:
            r = stock[p.id]
            lines.append(msg("STOCK_NOT_COUNTED", item=r.display_name) if r.stock_qty is None
                         else msg("STOCK_REPLY", item=r.display_name, qty=r.stock_qty, unit=r.unit))
        if result.status == "several" and len(result.choices) == MAX_CHOICES:
            lines.append(MORE_ITEMS)
    return "\n".join(lines)


# ------------------------------------------------------------------------------- "Kamran ka order deliver"
def _deliver(conn, user, name: str | None, words: str) -> str:
    from bot.messages import fit, msg, rs
    number = bill_number(words)
    if number is not None:
        bill = conn.execute(text("""
            SELECT b.id, b.bill_no, b.status, c.name AS customer FROM bills b LEFT JOIN customers c ON c.id = b.customer_id
            WHERE b.shop_id = :s AND b.bill_no = :n"""), {"s": user.shop_id, "n": number}).first()
        return _mark(conn, user, bill) if bill else msg("BILL_NOT_FOUND", text=f"bill #{number}")
    if not name:
        return NAME_MISSING

    people = _customers(conn, user, name)
    if not people:
        return msg("CUSTOMER_NOT_FOUND", name=fit(name, 60))
    waiting = conn.execute(text("""
        SELECT b.id, b.bill_no, b.status, b.total, c.name AS customer,
               to_char(b.confirmed_at AT TIME ZONE 'Asia/Karachi', 'FMDD Mon') AS day
        FROM bills b JOIN customers c ON c.id = b.customer_id
        WHERE b.shop_id = :s AND b.customer_id = ANY(:c) AND b.status = 'confirmed' AND b.delivered_at IS NULL
        ORDER BY b.confirmed_at DESC, b.id DESC LIMIT :most"""),
        {"s": user.shop_id, "c": [c.id for c in people], "most": MAX_BILLS}).all()
    if not waiting:
        return NOTHING_TO_DELIVER.format(customer=people[0].name if len(people) == 1 else fit(name, 60))
    if len(people) == 1 and len(waiting) == 1:
        return _mark(conn, user, waiting[0])
    lines = [f"#{b.bill_no}: {b.customer}, Rs {rs(float(b.total))}, {b.day}" for b in waiting]
    return "\n".join([*lines, WHICH_BILL.format(example=waiting[0].bill_no)])


def _mark(conn, user, bill) -> str:
    from backend.app.errors import AppError
    from backend.app.routers.payments import deliver_bill
    from bot.messages import msg
    if bill.status == "cancelled":
        return msg("BILL_ALREADY_CANCELLED", bill_no=bill.bill_no)
    try:
        deliver_bill(bill.id, user=user, conn=conn)
    except AppError as e:
        key = {"already_delivered": "DELIVER_ALREADY", "bill_not_confirmed": "DELIVER_NOT_CONFIRMED"}.get(e.code)
        if key is None:
            raise
        return msg(key, bill_no=bill.bill_no)
    return msg("DELIVERED", bill_no=bill.bill_no, customer=bill.customer or "customer")
