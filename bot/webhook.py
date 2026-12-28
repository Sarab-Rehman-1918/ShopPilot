"""
bot/webhook.py - everything the bot RECEIVES from WhatsApp.
Owner: Sarab (WBS task "WhatsApp connection", Week 2).

It checks Meta's signature, ignores repeated messages, and turns every message (text, voice note, contact
card, picture, button tap) into one simple Incoming object. The order steps (order -> customer name -> bill
-> PDF to the customer) are in bot/order_flow.py. They need Ali's database; without one the bot only says hello.

Run from the REPO ROOT:   py -m uvicorn server.main:app --port 8000      (address: /bot/webhook)
Settings (.env on a laptop, App Settings on Azure, never on GitHub):
    WA_VERIFY_TOKEN, WA_APP_SECRET, WA_ACCESS_TOKEN, WA_PHONE_NUMBER_ID
    DATABASE_URL, JWT_SECRET (Ali's backend) and GEMINI_API_KEY (Abbas's parser): needed for real orders
    GROQ_API_KEY: the backup for voice notes when Gemini does not answer
    BOT_TEST_MODE=1    only on the TEST server: "test bill" sends a sample PDF bill, and the bot says what it got
"""
import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from weakref import WeakValueDictionary

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool

from bot.messages import HELP_WORDS, NO_REPLY_TEXTS, NO_REPLY_TYPES, START_WORDS, STOP_WORDS, clean, is_word, msg
from bot.whatsapp import WhatsAppError, download_media, read_button_id, send_pdf_buttons, send_text, upload_pdf

load_dotenv()

VERIFY_TOKEN = os.environ["WA_VERIFY_TOKEN"]
APP_SECRET = os.environ["WA_APP_SECRET"]
PHONE_NUMBER_ID = os.environ["WA_PHONE_NUMBER_ID"]
TEST_MODE = os.environ.get("BOT_TEST_MODE") == "1"

log = logging.getLogger("uvicorn.error")                   # shows in the terminal and in Azure's Log stream
app = FastAPI()


@dataclass
class Incoming:
    """One WhatsApp message in a simple shape."""
    id: str
    sender: str                                            # "923001234567"
    kind: str                                              # text, audio, image, contacts, button, ...
    text: str = ""                                         # the text, or the words under a picture
    media_id: str | None = None                            # voice note, picture or file: give it to download_media()
    mime: str = ""                                         # the file's type, such as "image/jpeg"
    button: tuple[str, int] | None = None                  # ("CONFIRM", bill id) or ("PAID", payment id)
    choice: tuple | None = None                            # row of a list: ("CUSTOMER", order id, customer id)
    contacts: list[dict] = field(default_factory=list)     # [{"name": "Ali", "phone": "+923001234567"}]
    forwarded: bool = False
    reply_to: str | None = None                            # a button tap: the id of the message it was under


def read_message(m: dict) -> Incoming:
    """Meta's message -> Incoming."""
    kind = m.get("type") or "unsupported"
    part = m.get(kind)
    out = Incoming(id=m["id"], sender=m["from"], kind=kind)
    context = m.get("context") or {}
    out.forwarded = bool(context.get("forwarded") or context.get("frequently_forwarded"))
    out.reply_to = context.get("id")
    if kind == "text":
        out.text = part["body"]
    elif kind in ("audio", "image", "document"):
        out.media_id, out.text = part["id"], part.get("caption") or ""
        out.mime = str(part.get("mime_type") or ("image/jpeg" if kind == "image" else "")).split(";")[0].strip()
    elif kind == "interactive":                            # tap on a button of a normal message
        if part.get("list_reply"):
            picked = re.fullmatch(r"(CUSTOMER|ITEM|BILL|ADD)((?::[0-9]{1,18}){2,3})", str(part["list_reply"].get("id")))
            out.kind = "choice"
            out.choice = (picked[1], *map(int, picked[2][1:].split(":"))) if picked else None
        else:
            out.kind, out.button = "button", read_button_id((part.get("button_reply") or {}).get("id"))
    elif kind == "button":                                 # tap on a button of a template
        out.button = read_button_id(part.get("payload"))
    elif kind == "contacts":
        for card in part:
            phones = card.get("phones") or [{}]
            number = phones[0].get("wa_id") or phones[0].get("phone") or ""
            digits = "".join(c for c in number if c.isascii() and c.isdigit())
            if digits.startswith("0") and not digits.startswith("00"):
                digits = "92" + digits[1:]                 # 0300-1234567 -> 923001234567
            out.contacts.append({"name": (card.get("name") or {}).get("formatted_name") or "",
                                 "phone": "+" + digits.removeprefix("00") if digits else None})
    return out


# ------------------------------------------------------------------- saving messages (no duplicates)
_seen: OrderedDict[str, None] = OrderedDict()              # used only when there is no database
LOG_TYPES = {"text", "audio", "image", "document", "contacts", "interactive", "template"}


def _engine():
    """Ali's database, or None on a laptop without one."""
    if not (os.getenv("DATABASE_URL") and os.getenv("JWT_SECRET")):
        return None
    from backend.app.db import engine
    return engine


def is_new(m: dict) -> bool:
    """Save the message id. False if we already had it: Meta can send the same message twice."""
    engine = _engine()
    if engine is None:
        if m["id"] in _seen:
            return False
        _seen[m["id"]] = None
        if len(_seen) > 5000:
            _seen.popitem(last=False)
        return True
    from sqlalchemy import text
    kind = "interactive" if m.get("type") == "button" else m.get("type")
    with engine.begin() as conn:
        return conn.execute(text("""
            INSERT INTO message_log (direction, wa_message_id, counterpart_phone, message_type, status)
            VALUES ('in', :id, :phone, :type, 'received')
            ON CONFLICT (wa_message_id) DO NOTHING RETURNING id"""),
            {"id": m["id"], "phone": "+" + m["from"], "type": kind if kind in LOG_TYPES else "other"}).first() is not None


def save_sent(wamid: str | None, to: str, kind: str, shop_id: int | None = None,
              bill_id: int | None = None) -> None:
    """Save a message we sent, so Hannan's counter can add its cost."""
    engine = _engine()
    if engine is None or not wamid:
        return
    from counter.usage import log_outgoing
    with engine.begin() as conn:
        log_outgoing(conn, shop_id=shop_id, wa_message_id=wamid, to_phone="+" + to, message_type=kind,
                     bill_id=bill_id)


def save_status(status: dict) -> dict:
    """sent / delivered / read / failed, with its price. -> {"failed_now": bool, "warn_to": phone, "text": ...}"""
    engine = _engine()
    if engine is None:
        return {}
    from counter.usage import record_status
    from sqlalchemy import text
    with engine.begin() as conn:
        before = conn.execute(text("SELECT status FROM message_log WHERE wa_message_id = :w FOR UPDATE"),
                              {"w": status.get("id")}).scalar()
        result = record_status(conn, status)
        out = {"failed_now": result["status"] == "failed" != before}
        if result["warn"]:                                 # 80% or 100% of the shop's message budget
            out["warn_to"] = conn.execute(text("SELECT phone FROM users WHERE shop_id = :s AND role = 'owner' "
                                               "AND is_active ORDER BY id LIMIT 1"), {"s": result["shop_id"]}).scalar()
            out["text"], out["shop_id"] = result["text"], result["shop_id"]
        return out


# ------------------------------------------------------------------------------- the web addresses
@app.get("/webhook")
def verify(request: Request):
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and hmac.compare_digest(
            q.get("hub.verify_token", "").encode(), VERIFY_TOKEN.encode()):
        return Response(content=q.get("hub.challenge", ""), media_type="text/plain")
    raise HTTPException(status_code=403)


@app.post("/webhook")
async def receive(request: Request, tasks: BackgroundTasks):
    body = await request.body()
    expected = "sha256=" + hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), request.headers.get("X-Hub-Signature-256", "").encode()):
        raise HTTPException(status_code=401)
    for entry in json.loads(body).get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            number = (value.get("metadata") or {}).get("phone_number_id")
            if number and number != PHONE_NUMBER_ID:
                continue                                   # meant for another number of the same Meta account
            for m in value.get("messages", []):
                if not m.get("id") or not m.get("from"):
                    continue
                # If the database is down this fails, Meta gets an error and sends the message again later.
                if await run_in_threadpool(is_new, m):
                    tasks.add_task(process, m)
            for status in value.get("statuses", []):
                saved = await run_in_threadpool(save_status, status)
                if saved.get("failed_now") or saved.get("warn_to"):
                    tasks.add_task(after_status, status["id"], saved)
                if status.get("status") == "failed":
                    log.warning("bot: message failed, codes %s", [e.get("code") for e in status.get("errors", [])])
    return {"ok": True}


# ------------------------------------------------------------------------------- answering
async def reply(to: str, text: str, shop_id: int | None = None, bill_id: int | None = None) -> None:
    wamid = await send_text(to, text)
    await run_in_threadpool(save_sent, wamid, to, "text", shop_id, bill_id)


async def after_status(wamid: str, saved: dict) -> None:
    try:
        if saved.get("warn_to"):
            await reply(saved["warn_to"].lstrip("+"), saved["text"], saved["shop_id"])
        if saved.get("failed_now"):
            from bot import order_flow
            await order_flow.invoice_failed(_engine(), wamid)
    except Exception as e:
        log.error("bot: %s after a message status", type(e).__name__)


_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()      # one message at a time per phone


async def process(m: dict) -> None:
    """One bad message must never stop the others."""
    log.info("bot: %s from ***%s", m.get("type"), m["from"][-4:])      # never the text or the full number
    lock = _locks.setdefault(m["from"], asyncio.Lock())
    try:
        async with lock:
            await handle_message(read_message(m), lock)
    except WhatsAppError as e:
        log.error("bot: %s", e)
    except Exception as e:                                 # only the error's name: its text may hold customer data
        log.error("bot: %s while handling a %s message", type(e).__name__, m.get("type"))
        try:
            await reply(m["from"], msg("ERROR_GENERIC"))
        except Exception:
            log.error("bot: could not send the error message")


async def handle_message(m: Incoming, lock: asyncio.Lock) -> None:
    if m.kind in NO_REPLY_TYPES or (m.kind == "text" and clean(m.text) in NO_REPLY_TEXTS):
        return
    if TEST_MODE and await handle_test(m):
        return
    engine = _engine()
    if engine is not None:
        from bot.order_flow import Chat
        await Chat(m, engine, reply, lock).handle()
    # No database (a laptop, or the backend is off): only simple answers, no bills.
    elif m.kind == "text":
        if is_word(m.text, STOP_WORDS | START_WORDS):
            return
        await reply(m.sender, msg("HELP_SHOPKEEPER" if is_word(m.text, HELP_WORDS) else "ORDER_RECEIVED_ASK_NAME"))
    elif m.kind == "audio":
        await reply(m.sender, msg("VOICE_NOT_CLEAR"))
    elif m.kind == "image":
        await reply(m.sender, msg("PHOTO_NOT_SUPPORTED"))
    elif m.kind != "button":
        await reply(m.sender, msg("UNSUPPORTED_MESSAGE"))


# ------------------------------------------------------------------------------- test mode only
def _sample_pdf() -> bytes:
    from pdf.invoice import make_invoice_pdf
    from pdf.preview import sample_bills, sample_shop
    return make_invoice_pdf(sample_bills()["sent"], sample_shop())


async def handle_test(m: Incoming) -> bool:
    """BOT_TEST_MODE=1: shows on the phone that every kind of message works. True if it answered."""
    if m.kind == "text" and clean(m.text) == "test bill":
        media = await upload_pdf(await run_in_threadpool(_sample_pdf), "test_bill.pdf")
        wamid = await send_pdf_buttons(m.sender, media, "test_bill.pdf", "TEST: ye sample bill hai.",
                                       ["CONFIRM", "CHANGE"], bill_id=0)     # 0 = not a real bill
        await run_in_threadpool(save_sent, wamid, m.sender, "interactive")
    elif m.kind == "button" and (_engine() is None or m.button in (("CONFIRM", 0), ("CHANGE", 0))):
        await reply(m.sender, f"TEST: button mila: {m.button[0] if m.button else 'unknown'}")
    elif m.kind in ("audio", "image") and _engine() is None:
        content, mime = await download_media(m.media_id)   # kept in memory only, never saved
        await reply(m.sender, f"TEST: file mil gayi: {mime}, {len(content) // 1024 + 1} KB")
    elif m.kind == "contacts" and _engine() is None:
        await reply(m.sender, f"TEST: {len(m.contacts)} contact mile, "
                              f"{sum(1 for c in m.contacts if c['phone'])} ke saath number hai")
    else:
        return False
    return True
