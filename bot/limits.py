"""
bot/limits.py - so that no bill can cost more than it earns.
Owner: Sarab.

Each WhatsApp message costs about Rs 4.20, and a bill earns about Rs 30 (Rs 1,500 for 50 bills). Every message about
one bill is saved with that bill's id in message_log and counted here: at most MAX_MESSAGES_PER_BILL (7).
The payment check and the receipt always keep their place. What is not needed (a second "already confirmed", one more
question) is not sent when the others would not fit any more; then the person's message only gets blue ticks (free).
Messages about no bill (help, errors, khata) have a limit for each phone in 24 hours.
"""
from sqlalchemy import text

from bot.messages import SETTINGS


def used(conn, bill_id: int) -> int:
    return conn.execute(text("SELECT count(*) FROM message_log WHERE bill_id = :b AND direction = 'out' "
                             "AND status <> 'failed'"), {"b": bill_id}).scalar_one()


def kept(conn, bill_id: int) -> int:
    """Messages this bill still needs: the payment check to the shopkeeper and the receipt to the customer."""
    row = conn.execute(text("""
        SELECT ps.due > 0 AS due, EXISTS (SELECT 1 FROM payments p WHERE p.bill_id = :b AND p.status = 'pending_check') AS checking
        FROM bill_payment_status ps WHERE ps.bill_id = :b"""), {"b": bill_id}).first()
    return 2 if row is None or (row.due and not row.checking) else 1 if row.due else 0


def room(conn, bill_id: int, need: int = 1) -> bool:
    """Can this many more messages about the bill be sent, with the needed ones still to come?"""
    return used(conn, bill_id) + need + kept(conn, bill_id) <= SETTINGS["MAX_MESSAGES_PER_BILL"]


def questions(conn, phone: str, order_id: int) -> int:
    """What the bot already sent to the shopkeeper about an order that has no bill yet."""
    return conn.execute(text("""
        SELECT count(*) FROM message_log m JOIN orders o ON o.id = :o
        WHERE m.counterpart_phone = :p AND m.direction = 'out' AND m.bill_id IS NULL AND m.created_at >= o.created_at"""),
        {"p": phone, "o": order_id}).scalar_one()


def give_to_bill(conn, phone: str, order_id: int, bill_id: int) -> None:
    """The order became a bill: its questions count as messages of that bill."""
    conn.execute(text("""
        UPDATE message_log m SET bill_id = :b FROM orders o
        WHERE o.id = :o AND m.counterpart_phone = :p AND m.direction = 'out' AND m.bill_id IS NULL
          AND m.shop_id = o.shop_id AND m.created_at >= o.created_at"""), {"p": phone, "o": order_id, "b": bill_id})


def day_left(conn, phone: str, role: str) -> int:
    """How many messages about no bill this phone can still get in these 24 hours."""
    sent = conn.execute(text("""SELECT count(*) FROM message_log WHERE counterpart_phone = :p AND direction = 'out'
        AND bill_id IS NULL AND created_at > now() - interval '24 hours'"""), {"p": phone}).scalar_one()
    return SETTINGS[f"DAY_{role.upper()}"] - sent
