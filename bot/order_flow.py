"""
bot/order_flow.py - from a forwarded order to the bill on the customer's phone.
Owner: Sarab (WBS task "Order to customer", Week 3).

    shopkeeper forwards an order   -> Abbas's Parser reads the items (a voice note is turned into text first)
    shopkeeper types the name      -> Abbas's Customer finder (asks if two customers fit)
    unsure item                    -> Abbas's Product matcher gives choices, the shopkeeper picks
    everything clear               -> Ali's draft bill -> Hannan's PDF -> the customer, with Confirm and Change

"Ali ka khata", "Gree AC ka stock" and "Ali ka order deliver" are answered by Abbas's ai/chat_commands.py.
Also here: linking a phone to a shop with the PIN, saving customers from contact cards, STOP and START.
What happens after the customer taps Confirm or Change is in bot/confirm_change.py, payments in bot/payment_check.py.

What the bot is waiting for is kept in Ali's table bot_sessions, so a restart does not forget it. Messages from
one phone are handled one after the other; that works because the server runs as ONE process (server/start.sh).
Privacy: never log a name, a phone number or a message text.
"""
import asyncio
import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import text

from bot import confirm_change, limits, payment_check, whatsapp
from bot.messages import (ASK_CONTACT_CONSENT, CANCEL_WORDS, HELP_WORDS, LIMITS, LIST_BUTTONS, NO_WORDS, REPLIES, SETTINGS,
                          SILENT, START_WORDS, STOP_WORDS, YES_WORDS, fit, fit_lines, is_word, item_lines, msg,
                          payment_block, rs)

log = logging.getLogger("uvicorn.error")
NAME, ITEM = "waiting_customer_name", "waiting_item"
PHONE = re.compile(r"^\+[1-9][0-9]{7,14}$")
UNIT_OK = {("dozen", "piece"), ("pair", "piece")}           # Ali's billing turns these into pieces by itself
MAX_CONTACTS = 50
# Only a message with one of these words can be a command while the bot waits for a name or an item.
COMMAND_HINT = re.compile(r"khata|stock|deliver|udhaa?r|baqi|balance|کھات|اسٹاک|سٹاک|ڈیلیور|ادھار|باقی", re.IGNORECASE)
# The "delivered" answer comes ready from ai/chat_commands, so it is known by its words.
DELIVERED = re.compile(re.sub(r"\\\{\w+\\\}", ".+", re.escape(REPLIES["DELIVERED"])))
_later: set[asyncio.Task] = set()                           # keeps the "ask for the name" timers alive


@dataclass
class Sender:
    role: str                                               # shopkeeper, customer or unknown
    shop_id: int | None = None
    user: object = None                                     # Ali's CurrentUser, for a shopkeeper


# ------------------------------------------------------------------------------- database helpers
def close_names(typed: str, customers: list[dict], most: int = 3) -> list[dict]:
    """Customers whose name only looks like the typed or spoken one. The shopkeeper chooses; the bot never does."""
    from rapidfuzz import fuzz
    plain = lambda s: re.sub(r"\(.*?\)|[^a-z ]", " ", s.lower()).split()              # noqa: E731
    said = plain(typed)
    if not said:
        return []
    scored = []
    for c in customers:
        have = plain(c["name"])
        score = max(fuzz.ratio(" ".join(said), " ".join(have)), fuzz.ratio(said[0], have[0]) if have else 0)
        if score >= 72:
            scored.append((-score, c["id"], c))
    return [c for *_, c in sorted(scored, key=lambda x: x[:2])[:most]]


def find_sender(conn, phone: str) -> Sender:
    """An owner's own number is known from his login. Another phone of the shop is linked once with the PIN."""
    from backend.app.deps import CurrentUser
    row = conn.execute(text("""
        SELECT u.id, u.shop_id, u.role, u.name, u.phone FROM users u JOIN shops s ON s.id = u.shop_id
        WHERE u.phone = :p AND u.is_active AND s.is_active"""), {"p": phone}).first()
    if row is None:
        row = conn.execute(text("""
            SELECT u.id, u.shop_id, u.role, u.name, u.phone FROM bot_sessions b
            JOIN shops s ON s.id = b.shop_id AND s.is_active
            JOIN users u ON u.shop_id = s.id AND u.is_active AND u.role = 'owner'
            WHERE b.phone = :p AND b.role = 'shopkeeper' ORDER BY u.id LIMIT 1"""), {"p": phone}).first()
    if row is not None:
        return Sender("shopkeeper", row.shop_id, CurrentUser(*row))
    known = conn.execute(text("SELECT 1 FROM customers WHERE phone = :p AND is_active LIMIT 1"), {"p": phone}).first()
    return Sender("customer" if known else "unknown")


def load_session(conn, phone: str) -> dict:
    row = conn.execute(text("SELECT state, context, expires_at FROM bot_sessions WHERE phone = :p"),
                       {"p": phone}).mappings().first()
    if row is None:
        return {"state": "idle", "context": {}, "expired": False}
    return {"state": row["state"], "context": dict(row["context"]),
            "expired": row["expires_at"] is not None and row["expires_at"] <= datetime.now(timezone.utc)}


def save_session(conn, phone: str, state: str, context: dict | None = None, *, role: str, shop_id: int | None,
                 minutes: int | None = None) -> None:
    conn.execute(text("""
        INSERT INTO bot_sessions (phone, shop_id, role, state, context, expires_at)
        VALUES (:p, :sid, :role, :state, CAST(:ctx AS jsonb), now() + make_interval(mins => CAST(:mins AS int)))
        ON CONFLICT (phone) DO UPDATE SET shop_id = EXCLUDED.shop_id, role = EXCLUDED.role, state = EXCLUDED.state,
            context = EXCLUDED.context, bill_id = NULL, expires_at = EXCLUDED.expires_at"""),
        {"p": phone, "sid": shop_id, "role": role, "state": state, "ctx": json.dumps(context or {}), "mins": minutes})


def set_consent(conn, phone: str, stop: bool) -> bool:
    """STOP: no more messages from any shop. START: only undoes an earlier STOP. False if nothing to change."""
    rows = conn.execute(text("""
        INSERT INTO whatsapp_consents (shop_id, customer_id, phone, status, method)
        SELECT c.shop_id, c.id, c.phone, :new, 'whatsapp_reply'
        FROM customers c LEFT JOIN customer_consent_now n ON n.customer_id = c.id
        WHERE c.phone = :p AND (:stop OR (n.status = 'opted_out' AND n.method = 'whatsapp_reply'))
        RETURNING id"""), {"p": phone, "stop": stop, "new": "opted_out" if stop else "opted_in"}).all()
    return bool(rows)


def pin_shop(conn, pin: str) -> int | None:
    """The one shop with this PIN. None if no shop has it, or (to be safe) if two have it."""
    from backend.app.security import verify_password
    rows = conn.execute(text("SELECT id, whatsapp_pin_hash FROM shops "
                             "WHERE is_active AND whatsapp_pin_hash IS NOT NULL")).all()
    found = [r.id for r in rows if verify_password(pin, r.whatsapp_pin_hash)]
    return found[0] if len(found) == 1 else None


def shop_products(conn, shop_id: int) -> dict[int, dict]:
    rows = conn.execute(text("""
        SELECT p.id, p.display_name, p.model, p.variant, p.unit, p.retail_price, b.name AS brand, c.name AS category,
               COALESCE((SELECT array_agg(a.alias) FROM product_aliases a WHERE a.product_id = p.id), '{}') AS aliases
        FROM products p JOIN categories c ON c.id = p.category_id LEFT JOIN brands b ON b.id = p.brand_id
        WHERE p.shop_id = :sid AND p.is_active"""), {"sid": shop_id}).mappings().all()
    return {r["id"]: dict(r) for r in rows}


def stock_warnings(conn, bill_id: int) -> list[str]:
    rows = conn.execute(text("""
        SELECT p.display_name AS item, p.stock_qty AS qty, sum(i.quantity) AS ordered
        FROM bill_items i JOIN products p ON p.id = i.product_id
        WHERE i.bill_id = :b AND p.stock_qty IS NOT NULL
        GROUP BY p.id HAVING sum(i.quantity) > p.stock_qty ORDER BY p.id"""), {"b": bill_id}).mappings().all()
    return [msg("STOCK_SHORT_WARNING", **{**r, "qty": max(0, r["qty"])}) for r in rows]


def payment_line(details: list | None) -> str:
    names = {"bank_transfer": "Bank", "jazzcash": "JazzCash", "easypaisa": "Easypaisa"}
    parts = [f"{d.get('bank_name') or names.get(d.get('method'), '')} {d.get('account_number', '')} "
             f"({d.get('account_title', '')})" for d in details or []]
    return " / ".join(parts) or "dukaan se maloom karein"


def time_text(value: datetime) -> str:
    from zoneinfo import ZoneInfo
    t = value.astimezone(ZoneInfo("Asia/Karachi"))
    return f"{t.day} {t:%b}, {t.hour % 12 or 12}:{t:%M} {'am' if t.hour < 12 else 'pm'}"


# ------------------------------------------------------------------------------- one message
class Chat:
    """Handles one message. reply(to, text, shop_id) comes from webhook.py."""

    def __init__(self, m, engine, reply, lock):
        self.m, self.engine, self._reply, self.lock = m, engine, reply, lock
        self.phone = "+" + m.sender
        self.to = m.sender                                  # who gets the answers
        self.who = Sender("unknown")
        self.session: dict = {}
        self.bill: dict | None = None                       # the bill these messages are about: they count for it
        self.voice = False                                  # True once a voice note was turned into text

    async def db(self, work, *args):
        """Run work(conn, ...) in one transaction, away from the web server's own thread."""
        def run():
            with self.engine.begin() as conn:
                return work(conn, *args)
        return await run_in_threadpool(run)

    async def say(self, key: str, **values) -> None:
        if key not in SILENT:
            await self.write(msg(key, **values))

    async def write(self, words: str) -> None:
        if self.bill is None and not self.asking():
            left = await self.db(limits.day_left, self.phone, self.who.role)
            if left <= 0:
                return log.info("bot: day limit reached, nothing sent")
            if left == 1:
                words = msg("DAY_LIMIT")
        await self._reply(self.to, words, self.shop_id(), self.bill and self.bill["id"])

    def shop_id(self) -> int | None:
        """A customer belongs to no shop, but a message about a bill is always that shop's message."""
        return self.who.shop_id or (self.bill or {}).get("shop_id")

    async def extra(self, key: str, **values) -> None:
        """A message about a bill that is only sent while the bill has messages left. Otherwise blue ticks."""
        if await self.db(limits.room, self.bill["id"]):
            await self.say(key, **values)
        else:
            await self.blue_ticks()

    # ------------------------------------------------------------------- questions about an order without a bill
    def asking(self) -> bool:
        return self.who.role == "shopkeeper" and self.session.get("state") in (NAME, ITEM)

    async def may_ask(self) -> bool:
        """At most 4 questions for one order. After that it is dropped, and he is told how to write it at once."""
        order_id = self.session["context"].get("order_id")
        asked, left = await self.db(lambda c: (limits.questions(c, self.phone, order_id),
                                               limits.day_left(c, self.phone, "shopkeeper")))
        if asked < SETTINGS["MAX_QUESTIONS_PER_ORDER"] and left > 0:
            return True
        await self.close_order()
        await self.say("ORDER_TOO_MANY")
        return False

    async def log_sent(self, wamid: str, to: str, kind: str, bill_id: int | None = None,
                       template: str | None = None) -> None:
        from counter.usage import log_outgoing
        await self.db(lambda c: log_outgoing(c, shop_id=self.shop_id(), wa_message_id=wamid,
                                             to_phone="+" + to.lstrip("+"), message_type=kind,
                                             template_name=template, bill_id=bill_id))

    async def wait_for(self, state: str, context: dict, minutes: int = SETTINGS["ORDER_TIMEOUT_MINUTES"]) -> None:
        self.session = {"state": state, "context": context, "expired": False}
        await self.db(lambda c: save_session(c, self.phone, state, context, role=self.who.role,
                                             shop_id=self.who.shop_id, minutes=None if state == "idle" else minutes))

    async def close_order(self) -> None:
        order_id = self.session["context"].get("order_id")
        await self.db(lambda c: c.execute(text("UPDATE orders SET status = 'cancelled' WHERE id = :o AND shop_id = :s "
                                               "AND status = 'open'"), {"o": order_id, "s": self.who.shop_id}))
        await self.wait_for("idle", {})

    # --------------------------------------------------------------------------- who is writing?
    async def handle(self) -> None:
        m = self.m

        def start(conn):
            who = find_sender(conn, self.phone)
            if who.shop_id:
                conn.execute(text("UPDATE message_log SET shop_id = :s WHERE wa_message_id = :w AND shop_id IS NULL"),
                             {"s": who.shop_id, "w": m.id})
            return who, load_session(conn, self.phone)

        self.who, self.session = await self.db(start)
        if m.kind == "text":
            for words, stop, answer in ((STOP_WORDS, True, "STOP_CONFIRMED"), (START_WORDS, False, "START_CONFIRMED")):
                if is_word(m.text, words) and await self.db(set_consent, self.phone, stop):
                    return await self.say(answer)
        if m.kind == "button" and m.button and m.button[0] in ("CONFIRM", "CHANGE"):
            await confirm_change.button_tapped(self)
        elif m.kind == "button" and m.button and m.button[0] in ("PAID", "NOT_PAID"):
            await payment_check.paid_tapped(self)
            await self.blue_ticks()
        elif m.kind == "choice" and m.choice and m.choice[0] == "BILL":
            if len(m.choice) == 3:
                await payment_check.bill_picked(self)
        elif self.session["state"] == confirm_change.CHANGE and not self.session["expired"]:
            await confirm_change.change_written(self)
        elif m.kind in ("image", "document") and await self.is_payment():
            pass
        elif self.who.role == "shopkeeper":
            await self.shopkeeper()
            await self.blue_ticks()
        elif self.who.role == "unknown":
            await self.unknown()
        elif m.kind == "text" and await confirm_change.typed_answer(self):
            pass                                            # he typed "confirm" or "change" instead of tapping
        else:                                               # other messages from customers
            log.info("bot: a customer sent %s, not answered yet", m.button[0] if m.button else m.kind)

    async def blue_ticks(self) -> None:
        """Only after the work is done, so blue ticks tell the shopkeeper it worked (see SILENT in messages.py)."""
        try:
            await whatsapp.mark_read(self.m.id)
        except whatsapp.WhatsAppError as e:
            log.warning("bot: blue ticks not set, %s", e)

    async def is_payment(self) -> bool:
        """A picture from a customer is his payment screenshot. A shopkeeper's is one only if he has a bill to pay."""
        if self.who.role == "unknown":
            return False
        bills = await self.db(payment_check.unpaid_bills, self.phone)
        if self.who.role == "shopkeeper" and not bills:
            return False
        await payment_check.screenshot(self, bills)
        return True

    async def unknown(self) -> None:
        """A number we do not know. The right shop PIN links it to that shop."""
        s, digits = self.session, self.m.text.strip()
        locked = s["state"] == "pin_locked" and not s["expired"]
        if self.m.kind == "text" and re.fullmatch(r"[0-9]{4,8}", digits):
            if locked:
                return
            shop_id = await self.db(pin_shop, digits)
            if shop_id:
                await self.db(lambda c: save_session(c, self.phone, "idle", role="shopkeeper", shop_id=shop_id))
                self.who.shop_id = shop_id
                name = await self.db(lambda c: c.execute(text("SELECT name FROM shops WHERE id = :s"),
                                                         {"s": shop_id}).scalar_one())
                return await self.say("PIN_OK", shop=name)
            tries = 1 + (s["context"].get("tries", 0) if not s["expired"] else 0)
            left = SETTINGS["PIN_TRIES"] - tries
            lock_minutes = SETTINGS["PIN_LOCK_MINUTES"]
            await self.db(lambda c: save_session(
                c, self.phone, "pin_locked" if left <= 0 else "unknown_told", {"tries": tries}, role="unknown",
                shop_id=None, minutes=lock_minutes if left <= 0 else 60 * SETTINGS["UNKNOWN_SENDER_REPLY_HOURS"]))
            return await (self.say("PIN_LOCKED", minutes=lock_minutes) if left <= 0
                          else self.say("PIN_WRONG", tries_left=left))
        if s["state"] in ("unknown_told", "pin_locked") and not s["expired"]:
            return                                          # told once a day: every answer costs money
        await self.db(lambda c: save_session(c, self.phone, "unknown_told", role="unknown", shop_id=None,
                                             minutes=60 * SETTINGS["UNKNOWN_SENDER_REPLY_HOURS"]))
        await self.say("UNKNOWN_SENDER")

    # --------------------------------------------------------------------------- the shopkeeper
    async def shopkeeper(self) -> None:
        m, timed_out, source = self.m, False, "whatsapp_text"
        if self.session["state"] in (NAME, ITEM) and self.session["expired"]:
            await self.close_order()
            await self.say("ORDER_TIMED_OUT", minutes=SETTINGS["ORDER_TIMEOUT_MINUTES"])
            timed_out = True
        state = self.session["state"]
        if m.kind == "audio":                               # from here on a voice note is the same as typed text
            if state == NAME and m.forwarded:               # a second order: do not pay for hearing it
                return await self.still_waiting()
            if not await self.hear():
                return
            source = "whatsapp_voice"

        if m.kind == "contacts":
            await self.contacts_arrived()
        elif m.kind == "button":
            if m.button and m.button[0] in ("YES", "NO"):
                await self.contacts_answer(m.button[0] == "YES")
        elif m.kind == "choice":
            await self.picked()
        elif m.kind == "image":
            await self.say("PHOTO_NOT_SUPPORTED")
        elif m.kind != "text":
            await self.say("UNSUPPORTED_MESSAGE")
        elif is_word(m.text, HELP_WORDS):
            await self.say("HELP_SHOPKEEPER")
        elif state in (NAME, ITEM) and is_word(m.text, CANCEL_WORDS):
            await self.close_order()
            await self.say("ORDER_CANCELLED")
        elif state in (NAME, ITEM, confirm_change.FIX) and await self.command_meanwhile():
            pass                                            # answered; the bot still waits for the name or item
        elif state == NAME:
            await (self.still_waiting() if m.forwarded else self.name_typed())
        elif state == ITEM:
            await (self.next_step() if m.forwarded or "item" not in self.session["context"] else self.item_typed())
        elif state == confirm_change.FIX and not self.session["expired"] and not m.forwarded:
            await confirm_change.fix_written(self)
        else:
            await self.new_order(m.text, source, quiet=timed_out)

    async def still_waiting(self) -> None:
        if await self.may_ask():
            await self.say("ORDER_STILL_WAITING")

    async def hear(self) -> bool:
        """Voice note -> self.m.text, with Abbas's voice_orders. False if it could not be used (the sender is told)."""
        from ai.voice_orders import read_voice
        content, mime = await whatsapp.download_media(self.m.media_id)      # kept in memory only, never saved
        heard = await run_in_threadpool(read_voice, content, mime or "audio/ogg", SETTINGS["VOICE_MAX_SECONDS"])
        if heard.problem == "too_long":
            await self.say("VOICE_TOO_LONG", seconds=SETTINGS["VOICE_MAX_SECONDS"])
        elif heard.problem and self.bill:                   # the customer's change of a bill
            await self.extra("VOICE_NOT_CLEAR")
        elif heard.problem:
            await self.say("VOICE_NOT_CLEAR")
        else:
            self.m.kind, self.m.text, self.voice = "text", heard.text, True
        return heard.problem is None

    async def command(self, parsed, words: str) -> bool:
        """Khata, stock or delivered: answer it. A forwarded message is a customer's words, never a command."""
        from ai.chat_commands import answer
        if self.m.forwarded:
            return False
        if self.asking() and await self.db(limits.day_left, self.phone, "shopkeeper") <= 0:
            return False
        reply = await self.db(answer, self.who.user, parsed, words)
        if reply and not ("DELIVERED" in SILENT and DELIVERED.fullmatch(reply)):
            await self.write(fit_lines(reply, LIMITS["text"]))
        return bool(reply)

    async def command_meanwhile(self) -> bool:
        """"Bilal ka khata" while an order waits for its name must not send that order to Bilal."""
        if self.m.forwarded or not COMMAND_HINT.search(self.m.text):
            return False
        return await self.command(await self.read(self.m.text), self.m.text)

    async def read(self, words: str):
        from ai import parser
        return await run_in_threadpool(parser.parse_message, words)

    async def new_order(self, words: str, source: str, quiet: bool = False, parsed=None) -> None:
        started = asyncio.get_running_loop().time()
        parsed = parsed or await self.read(words)
        if await self.command(parsed, words):
            return
        intent = getattr(parsed.intent, "value", parsed.intent)
        if intent != "order":
            if not quiet:
                await self.say("UNKNOWN_MESSAGE")
            return
        if not parsed.items:
            return await self.say("ORDER_NO_ITEMS")
        # In a FORWARDED message the name can be the shopkeeper's own ("Ali bhai 2 AC bhej dein"), so the bill
        # could go to the wrong person. Only a name typed by the shopkeeper counts.
        typed = None if self.m.forwarded else parsed.customer_name

        def save(conn):
            from backend.app.routers.orders import OrderIn, create_order
            return create_order(OrderIn(source=source, order_text=words, customer_name_typed=typed and typed[:120],
                                        wa_message_id=self.m.id, from_phone=self.phone,
                                        parsed=parsed.model_dump(mode="json")), user=self.who.user, conn=conn)["id"]

        order_id = await self.db(save)
        await self.wait_for(NAME, {"order_id": order_id})
        if typed:
            return await self.find_customer(typed)
        # The name usually comes right after the order. Ask only if it does not.
        left = SETTINGS["NAME_WAIT_SECONDS"] - (asyncio.get_running_loop().time() - started)
        task = asyncio.create_task(self.ask_name_later(order_id, max(0, left)))
        _later.add(task)
        task.add_done_callback(_later.discard)

    async def ask_name_later(self, order_id: int, seconds: float) -> None:
        try:
            await asyncio.sleep(seconds)
            async with self.lock:
                now = await self.db(load_session, self.phone)
                if now["state"] == NAME and now["context"] == {"order_id": order_id}:
                    await self.say("ORDER_RECEIVED_ASK_NAME")
        except Exception as e:
            log.error("bot: %s while asking for the name", type(e).__name__)

    # --------------------------------------------------------------------------- customer
    async def name_typed(self) -> None:
        name = self.m.text
        known = self.session["context"].get("typed")
        if known and is_word(name, YES_WORDS):              # "haan" to "kya in mein se koi hai?": which one?
            return await self.find_customer(known)
        if known and is_word(name, NO_WORDS):
            if await self.may_ask():
                await self.say("CUSTOMER_NOT_FOUND", name=known)
            return
        latin = re.search(r"[a-zA-Z]", name)
        # "Bilal bhai 2 Alpha fan" is a new order, not the name of the last one. A voice note may be in Urdu script
        # with the numbers as words ("do Alpha fan"), so it is always read by the Parser, which also writes names in
        # English letters.
        if self.voice or not latin or re.match(r"\s*\d|(\S+\s+){1,5}\d+\s+\S", name):
            parsed = await self.read(name)
            if await self.another_order(parsed):
                return
            if not latin or (self.voice and parsed.customer_name):
                name = parsed.customer_name or ""
            if not name:
                if await self.may_ask():
                    await self.say("ORDER_RECEIVED_ASK_NAME")
                return
        await self.find_customer(name)

    async def another_order(self, parsed) -> bool:
        """He sent a new order while the last one still waited for its name: drop the old one and take the new one."""
        if getattr(parsed.intent, "value", parsed.intent) != "order" or not parsed.items:
            return False
        old = await self.db(lambda c: c.execute(text("SELECT order_text FROM orders WHERE id = :o AND shop_id = :s"),
                                                {"o": self.session["context"]["order_id"], "s": self.who.shop_id}).scalar())
        await self.close_order()
        await self.say("ORDER_REPLACED", text=fit(old or "", 200))          # an order must never vanish unseen
        await self.new_order(self.m.text, "whatsapp_voice" if self.voice else "whatsapp_text", parsed=parsed)
        return True

    async def find_customer(self, typed: str) -> None:
        from ai.customer_finder import find_customer
        rows = await self.db(lambda c: [dict(r) for r in c.execute(text(
            "SELECT id, name, business_name, area FROM customers WHERE shop_id = :s AND is_active ORDER BY id"),
            {"s": self.who.shop_id}).mappings()])
        result = find_customer(typed, rows)
        context = {**self.session["context"], "asked": True}
        if result.status == "found":
            return await self.customer_known(result.customer_id)
        shown = context["typed"] = fit(typed or self.m.text, 60)
        await self.wait_for(NAME, context)
        if not await self.may_ask():
            return
        if result.status != "ask":
            close = close_names(shown, rows)
            if not close:
                return await self.say("CUSTOMER_NOT_FOUND", name=shown)
            return await self.send_list(msg("CUSTOMER_CLOSE", name=shown), "CUSTOMER", [
                (f"CUSTOMER:{context['order_id']}:{r['id']}", r["name"],
                 ", ".join(x for x in (r["business_name"], r["area"]) if x)) for r in close])
        await self.send_list(msg("CUSTOMER_PICK", name=shown, count=len(result.choices)), "CUSTOMER", [
            (f"CUSTOMER:{context['order_id']}:{c.id}", c.name,
             ", ".join(x for x in (c.business_name, c.area) if x)) for c in result.choices])

    async def customer_known(self, customer_id: int) -> None:
        order_id = self.session["context"]["order_id"]
        changed = await self.db(lambda c: c.execute(text("""
            UPDATE orders SET customer_id = :c WHERE id = :o AND shop_id = :s AND status = 'open'
              AND EXISTS (SELECT 1 FROM customers WHERE id = :c AND shop_id = :s AND is_active)"""),
            {"c": customer_id, "o": order_id, "s": self.who.shop_id}).rowcount)
        if changed:
            await self.wait_for(ITEM, {**self.session["context"], "picks": {}})
            await self.next_step()

    async def send_list(self, body: str, button: str, rows: list[tuple]) -> None:
        wamid = await whatsapp.send_list(self.to, body, LIST_BUTTONS[button], rows)
        # A list about a bill is saved as "text": "interactive" with a bill means its invoice (confirm_change.py).
        await self.log_sent(wamid, self.to, "text" if self.bill else "interactive", self.bill and self.bill["id"])

    # --------------------------------------------------------------------------- items
    async def load_items(self):
        """The order's items and the shop's products."""
        from ai.parser_schema import ParsedMessage

        def load(conn):
            row = conn.execute(text("SELECT parsed FROM orders WHERE id = :o AND shop_id = :s"),
                               {"o": self.session["context"]["order_id"], "s": self.who.shop_id}).first()
            return ParsedMessage.model_validate(row.parsed).items, shop_products(conn, self.who.shop_id)
        return await self.db(load)

    @staticmethod
    def match(item, products: dict[int, dict]):
        """-> (product id or None if unsure, the likely product ids)"""
        from ai.product_matcher import Product, match_item
        r = match_item(item, [Product.from_row(p) for p in products.values()])
        choices = [p.id for p in r.choices]
        if r.matched.needs_review or r.matched.product_id is None:
            return None, choices
        said, sold = getattr(item.unit, "value", item.unit), products[r.matched.product_id]["unit"]
        if said and said != sold and (said, sold) not in UNIT_OK:
            return None, choices                            # "2 box" of something sold by the piece: ask
        return r.matched.product_id, choices

    async def next_step(self) -> None:
        """Ask about the first unclear item. When none is left, make the bill and send it."""
        context = self.session["context"]
        items, products = await self.load_items()
        picks, lines = context.get("picks", {}), []
        for n, item in enumerate(items):
            pick = picks.get(str(n))
            if pick:                                        # chosen by the shopkeeper: his word is final
                lines.append({"product_id": pick["id"], "text": item.text[:200], "quantity": pick["qty"],
                              "match_confidence": 1.0, "needs_review": False})
                continue
            product_id, choices = await run_in_threadpool(self.match, item, products)
            if product_id is None:
                return await self.ask_item(n, item.text, choices, products)
            lines.append({"product_id": product_id, "text": item.text[:200], "quantity": item.quantity,
                          "unit": getattr(item.unit, "value", item.unit), "needs_review": False})
        await self.wait_for("idle", {})
        await self.make_bill(context["order_id"], lines)

    async def ask_item(self, n: int, words: str, choices: list[int], products: dict[int, dict]) -> None:
        context = {**self.session["context"], "item": n}
        await self.wait_for(ITEM, context)
        if not await self.may_ask():
            return
        if not choices:
            return await self.say("ITEM_NOT_UNDERSTOOD", text=fit(words, 100))
        await self.send_list(msg("ITEM_PICK", text=fit(words, 100)), "ITEM", [
            (f"ITEM:{context['order_id']}:{n}:{i}", products[i]["display_name"],
             f"{fit(products[i]['display_name'], 50)}, Rs {rs(float(products[i]['retail_price']))}") for i in choices])

    async def item_typed(self) -> None:
        context = self.session["context"]
        items, products = await self.load_items()
        n = context["item"]
        parsed = await self.read(self.m.text)
        if not parsed.items:
            return await self.ask_item(n, self.m.text, [], products)
        product_id, choices = await run_in_threadpool(self.match, parsed.items[0], products)
        if product_id is None:
            return await self.ask_item(n, self.m.text, choices, products)
        said = parsed.items[0].quantity
        await self.item_known(n, product_id, said if said > 1 else self.pieces(items[n], products[product_id]))

    @staticmethod
    def pieces(item, product: dict) -> int:
        """2 dozen of something sold by the piece = 24."""
        unit = getattr(item.unit, "value", item.unit)
        return item.quantity * ({"dozen": 12, "pair": 2}.get(unit, 1) if product["unit"] == "piece" else 1)

    async def item_known(self, n: int, product_id: int, quantity: int) -> None:
        context = self.session["context"]
        picks = {**context.get("picks", {}), str(n): {"id": product_id, "qty": quantity}}
        await self.wait_for(ITEM, {**context, "picks": picks})
        await self.next_step()

    async def picked(self) -> None:
        """The shopkeeper tapped a row of a list. A tap on an old list is ignored."""
        kind, *ids = self.m.choice or (None,)
        context = self.session["context"]
        if not ids or context.get("order_id") != ids[0]:
            return
        if kind == "CUSTOMER" and self.session["state"] == NAME and len(ids) == 2:
            await self.customer_known(ids[1])
        elif kind == "ITEM" and self.session["state"] == ITEM and len(ids) == 3 and context.get("item") == ids[1]:
            items, products = await self.load_items()
            if ids[2] in products:
                await self.item_known(ids[1], ids[2], self.pieces(items[ids[1]], products[ids[2]]))

    # --------------------------------------------------------------------------- the bill
    async def make_bill(self, order_id: int, lines: list[dict]) -> None:
        def draft(conn):
            from backend.app.routers.orders import DraftBillIn, draft_bill
            bill = draft_bill(order_id, DraftBillIn(items=lines), user=self.who.user, conn=conn)
            limits.give_to_bill(conn, self.phone, order_id, bill["id"])
            return bill, stock_warnings(conn, bill["id"]), limits.room(conn, bill["id"], 4)

        bill, warnings, fits = await self.db(draft)
        self.bill = {"id": bill["id"], "shop_id": self.who.shop_id}
        if warnings and fits:      # only if a Change still fits after it; the dashboard shows low stock anyway
            await self.write("\n".join(warnings))
        await self.send_bill(bill["id"], bill["customer"]["name"])

    async def send_bill(self, bill_id: int, customer: str, done: str = "INVOICE_SENT", **more) -> bool:
        """The PDF goes only to the phone saved for this bill's customer (security check 4.4).
        True if it was sent to him; False if the shopkeeper got it instead. done: what the shopkeeper is told."""
        from backend.app.errors import AppError
        from counter.usage import budget_check

        def prepare(conn):
            """-> why the customer cannot get it (or None), the bill, and if he wrote to us in the last day"""
            from backend.app.routers.bills import send_bill
            from backend.app.services.billing import bill_detail
            budget = budget_check(conn, self.who.shop_id)
            if budget["state"] == "reached":
                return msg("BUDGET_REACHED", budget=rs(budget["budget_pkr"])), None, False
            try:
                send_bill(bill_id, user=self.who.user, conn=conn)
            except AppError as e:
                if e.code not in ("customer_no_phone", "consent_missing"):
                    raise
                stopped = conn.execute(text("""
                    SELECT n.status = 'opted_out' FROM bills b JOIN customer_consent_now n
                    ON n.customer_id = b.customer_id WHERE b.id = :b"""), {"b": bill_id}).scalar()
                return msg("CUSTOMER_OPTED_OUT" if stopped else "NO_PHONE_OR_CONSENT", customer=customer), None, False
            bill = bill_detail(conn, self.who.shop_id, bill_id)
            recent = conn.execute(text("""SELECT 1 FROM message_log WHERE counterpart_phone = :p AND direction = 'in'
                AND created_at > now() - interval '23 hours 30 minutes' LIMIT 1"""),
                {"p": bill["customer"]["phone"]}).first()
            # "Change" only while its question and the new invoice still fit after this one.
            change = bill["change_count"] < SETTINGS["MAX_CHANGES"] and limits.room(conn, bill_id, 3)
            answer = limits.room(conn, bill_id, 2)          # is there still a message for "bill #3 confirm"?
            return None, (bill, change, answer), recent is not None

        problem, found, recent = await self.db(prepare)
        media, filename = await upload_bill(self.db, self.who.user, bill_id)
        if problem:
            await self.pdf_to_shopkeeper(media, filename, problem, bill_id)
            return False

        bill, change, answer = found
        values = [bill["customer"]["name"], bill["shop"]["name"], rs(bill["total"]),
                  payment_line(bill["payment_details"]), time_text(bill["expires_at"])]
        to = bill["customer"]["phone"]
        try:
            if recent:                                      # he wrote in the last 24 hours: no template needed
                wamid = await whatsapp.send_pdf_buttons(to, media, filename, invoice_card(bill, change, answer),
                                                        ["CONFIRM", "CHANGE"] if change else ["CONFIRM"], bill_id)
            else:
                wamid = await whatsapp.send_template(to, "invoice_pdf", values, ref_id=bill_id, media_id=media,
                                                     filename=filename)
        except whatsapp.WhatsAppError as e:
            log.error("bot: invoice not sent, %s", e)
            await self.pdf_to_shopkeeper(media, filename, msg("INVOICE_NOT_DELIVERED", customer=customer), bill_id)
            return False
        await self.log_sent(wamid, to, "interactive" if recent else "template", bill_id,
                            None if recent else "invoice_pdf")
        await self.say(done, customer=customer, total=rs(bill["total"]), **more)
        return True

    async def pdf_to_shopkeeper(self, media: str, filename: str, why: str, bill_id: int) -> None:
        wamid = await whatsapp.send_pdf(self.to, media, filename, why)
        await self.log_sent(wamid, self.to, "document", bill_id)

    # --------------------------------------------------------------------------- contact cards
    async def contacts_arrived(self) -> None:
        good = {c["phone"]: c for c in self.session["context"].get("contacts", [])}
        for c in self.m.contacts:
            name = " ".join(c["name"].split())[:120]
            if not c["phone"] or not PHONE.match(c["phone"]):
                await self.say("CONTACT_NO_NUMBER", name=name or "?")
            elif len(good) < MAX_CONTACTS:
                good[c["phone"]] = {"name": name or c["phone"], "phone": c["phone"]}
        if not good:
            return
        # Kept in the session only until the shopkeeper answers. An order that is waiting stays waiting.
        await self.wait_for(self.session["state"] if self.session["state"] in (NAME, ITEM) else "waiting_consent",
                            {**self.session["context"], "contacts": list(good.values())})
        if not ASK_CONTACT_CONSENT:
            return await self.contacts_answer(True)
        wamid = await whatsapp.send_buttons(self.to, msg("CONTACTS_CONSENT_ASK", count=len(good)),
                                            ["YES", "NO"], 0)
        await self.log_sent(wamid, self.to, "interactive")

    async def contacts_answer(self, agreed: bool) -> None:
        context = dict(self.session["context"])
        contacts = context.pop("contacts", None)
        if not contacts or self.session["expired"]:
            return

        def save(conn):
            new = 0
            for c in contacts:
                row = conn.execute(text("""INSERT INTO customers (shop_id, name, phone) VALUES (:s, :n, :p)
                    ON CONFLICT (shop_id, phone) DO NOTHING RETURNING id"""),
                    {"s": self.who.shop_id, "n": c["name"], "p": c["phone"]}).first()
                new += row is not None
                # Never overrides a customer who wrote STOP: only he can undo that.
                conn.execute(text("""
                    INSERT INTO whatsapp_consents (shop_id, customer_id, phone, status, method, recorded_by_user_id)
                    SELECT c.shop_id, c.id, c.phone, 'opted_in', 'contact_card', :u FROM customers c
                    WHERE c.shop_id = :s AND c.phone = :p
                      AND NOT EXISTS (SELECT 1 FROM customer_consent_now n WHERE n.customer_id = c.id)"""),
                    {"u": self.who.user.user_id, "s": self.who.shop_id, "p": c["phone"]})
            return new

        new = await self.db(save) if agreed else 0
        state = self.session["state"]
        await self.wait_for(state if state in (NAME, ITEM) else "idle", context)
        if agreed and state == NAME and len(contacts) == 1:
            # He wrote "Hamza", was told Hamza is not saved, and sent Hamza's contact: the bill can go now.
            from ai.customer_finder import find_customer
            row = await self.db(lambda c: c.execute(text("SELECT id, name, business_name, area FROM customers "
                "WHERE shop_id = :s AND phone = :p AND is_active"),
                {"s": self.who.shop_id, "p": contacts[0]["phone"]}).mappings().first())
            if row and context.get("typed") and find_customer(context["typed"], [dict(row)]).status == "found":
                return await self.customer_known(row["id"])
            if row and not await self.may_ask():
                return
            if row:                                         # another name: his order? Ask, a bill must not go wrong
                return await self.send_list(msg("CONTACT_FOR_ORDER", name=fit(row["name"], 60)), "CUSTOMER", [
                    (f"CUSTOMER:{context['order_id']}:{row['id']}", row["name"], "")])
        await (self.say("CONTACTS_SAVED", saved=new, skipped=len(contacts) - new) if agreed
               else self.say("CONTACTS_NOT_SAVED"))


def invoice_card(bill: dict, change: bool, answer: bool = True) -> str:
    """The text under the invoice PDF. WhatsApp allows 1,024 characters: a long bill shows fewer items, never a
    shorter payment part."""
    for most in (6, 4, 2, 1):
        card = msg("INVOICE_CARD", customer=fit(bill["customer"]["name"], 60), shop=fit(bill["shop"]["name"], 60),
                   total=rs(bill["total"]), payment=payment_block(bill["payment_details"]),
                   ticks="" if answer else " (blue tick ✔✔ = confirm ho gaya)",
                   until=time_text(bill["expires_at"]), items=item_lines(bill["lines"], most),
                   change="✏️ Kuch badalna ho to *Change* dabayein" if change
                   else "✏️ Kuch badalna ho to dukaan se baat karein")
        if len(card) <= 1024:
            break
    return fit_lines(card, 1024)


async def upload_bill(db, user, bill_id: int) -> tuple[str, str]:
    """Hannan's PDF of the bill, given to WhatsApp. -> (media id, file name)"""
    def make(conn):
        from backend.app.routers.bills import bill_pdf
        return bytes(bill_pdf(bill_id, user=user, conn=conn).body)
    filename = f"invoice_{bill_id}.pdf"
    return await whatsapp.upload_pdf(await db(make), filename), filename


async def invoice_failed(engine, wamid: str) -> None:
    """WhatsApp said later that an invoice did not arrive: the shopkeeper gets the PDF to send himself."""
    from backend.app.deps import CurrentUser

    async def db(work):
        def run():
            with engine.begin() as conn:
                return work(conn)
        return await run_in_threadpool(run)

    row = await db(lambda c: c.execute(text("""
        SELECT b.id AS bill_id, b.shop_id, cu.name AS customer, asked.counterpart_phone AS shopkeeper,
               u.id AS uid, u.role, u.name, u.phone
        FROM message_log m JOIN bills b ON b.id = m.bill_id JOIN customers cu ON cu.id = b.customer_id
        JOIN orders o ON o.id = b.order_id JOIN message_log asked ON asked.id = o.message_id
        JOIN users u ON u.id = b.created_by_user_id
        WHERE m.wa_message_id = :w AND m.direction = 'out' AND m.counterpart_phone = cu.phone
          AND m.message_type IN ('interactive', 'template') AND m.template_name IS DISTINCT FROM 'payment_received'"""),
        {"w": wamid}).mappings().first())
    if row is None:
        return
    to = row["shopkeeper"].lstrip("+")
    media, filename = await upload_bill(db, CurrentUser(row["uid"], row["shop_id"], row["role"], row["name"],
                                                        row["phone"]), row["bill_id"])
    sent = await whatsapp.send_pdf(to, media, filename, msg("INVOICE_NOT_DELIVERED", customer=row["customer"]))
    from counter.usage import log_outgoing
    await db(lambda c: log_outgoing(c, shop_id=row["shop_id"], wa_message_id=sent, to_phone="+" + to,
                                    message_type="document", bill_id=row["bill_id"]))
