"""
bot/webhook.py - everything the bot RECEIVES from WhatsApp.
Owner: Sarab (WBS task "WhatsApp connection", Week 2).

It checks Meta's signature, ignores repeated messages, and turns every message (text, voice note, contact
card, picture, button tap) into one simple Incoming object. The order steps (customer name -> bill -> Confirm
-> Paid) are the next task, "Order to customer": they will take this Incoming object in handle_message().

Run from the REPO ROOT:   py -m uvicorn server.main:app --port 8000      (address: /bot/webhook)
Settings (.env on a laptop, App Settings on Azure, never on GitHub):
    WA_VERIFY_TOKEN, WA_APP_SECRET, WA_ACCESS_TOKEN, WA_PHONE_NUMBER_ID
    BOT_TEST_MODE=1    only on the TEST server: "test bill" sends a sample PDF bill, and the bot says what it got
"""
import hashlib
import hmac
import json
import logging
import os
from collections import OrderedDict
from dataclasses import dataclass, field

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
    media_id: str | None = None                            # voice note or picture: give it to download_media()
    button: tuple[str, int] | None = None                  # ("CONFIRM", bill id) or ("PAID", payment id)
    contacts: list[dict] = field(default_factory=list)     # [{"name": "Ali", "phone": "+923001234567"}]
    forwarded: bool = False


def read_message(m: dict) -> Incoming:
    """Meta's message -> Incoming."""
    kind = m.get("type") or "unsupported"
    part = m.get(kind)
    out = Incoming(id=m["id"], sender=m["from"], kind=kind)
    context = m.get("context") or {}
    out.forwarded = bool(context.get("forwarded") or context.get("frequently_forwarded"))
    if kind == "text":
        out.text = part["body"]
    elif kind in ("audio", "image"):
        out.media_id, out.text = part["id"], part.get("caption") or ""
    elif kind == "interactive":                            # tap on a button of a normal message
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


def save_sent(wamid: str | None, to: str, kind: str) -> None:
    """Save a message we sent, so Hannan's counter can add its cost."""
    engine = _engine()
    if engine is None or not wamid:
        return
    from counter.usage import log_outgoing
    with engine.begin() as conn:
        log_outgoing(conn, shop_id=None, wa_message_id=wamid, to_phone="+" + to, message_type=kind)


def save_status(status: dict) -> None:
    """sent / delivered / read / failed, with its price."""
    engine = _engine()
    if engine is None:
        return
    from counter.usage import record_status
    with engine.begin() as conn:
        # "Order to customer" adds: if the result has "warn", send result["text"] to the shopkeeper.
        record_status(conn, status)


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
                await run_in_threadpool(save_status, status)
                if status.get("status") == "failed":
                    log.warning("bot: message failed, codes %s", [e.get("code") for e in status.get("errors", [])])
    return {"ok": True}


# ------------------------------------------------------------------------------- answering
async def reply(to: str, text: str) -> None:
    wamid = await send_text(to, text)
    await run_in_threadpool(save_sent, wamid, to, "text")


async def process(m: dict) -> None:
    """One bad message must never stop the others."""
    log.info("bot: %s from ***%s", m.get("type"), m["from"][-4:])      # never the text or the full number
    try:
        await handle_message(read_message(m))
    except WhatsAppError as e:
        log.error("bot: %s", e)
    except Exception as e:                                 # only the error's name: its text may hold customer data
        log.error("bot: %s while handling a %s message", type(e).__name__, m.get("type"))
        try:
            await reply(m["from"], msg("ERROR_GENERIC"))
        except Exception:
            log.error("bot: could not send the error message")


async def handle_message(m: Incoming) -> None:
    """What the bot answers TODAY. The task "Order to customer" replaces these answers with the real steps."""
    if m.kind in NO_REPLY_TYPES or (m.kind == "text" and clean(m.text) in NO_REPLY_TEXTS):
        return
    if m.kind == "text" and (is_word(m.text, STOP_WORDS) or is_word(m.text, START_WORDS)):
        log.warning("bot: STOP or START received, not saved yet (Order to customer)")
        return
    if TEST_MODE and await handle_test(m):
        return
    if m.kind == "button":
        log.info("bot: button %s", m.button)               # Confirm and change / Payment check come here
    elif m.kind == "text":
        await reply(m.sender, msg("HELP_SHOPKEEPER" if is_word(m.text, HELP_WORDS) else "ORDER_RECEIVED_ASK_NAME"))
    elif m.kind == "audio":
        await reply(m.sender, msg("VOICE_NOT_CLEAR"))      # until Abbas's "Voice to text" is ready
    elif m.kind == "image":
        await reply(m.sender, msg("PHOTO_NOT_SUPPORTED"))
    else:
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
                                       ["CONFIRM", "CHANGE"], bill_id=1)
        await run_in_threadpool(save_sent, wamid, m.sender, "interactive")
    elif m.kind == "button":
        await reply(m.sender, f"TEST: button mila: {m.button[0] if m.button else 'unknown'}")
    elif m.kind in ("audio", "image"):
        content, mime = await download_media(m.media_id)   # kept in memory only, never saved
        await reply(m.sender, f"TEST: file mil gayi: {mime}, {len(content) // 1024 + 1} KB")
    elif m.kind == "contacts":
        await reply(m.sender, f"TEST: {len(m.contacts)} contact mile, "
                              f"{sum(1 for c in m.contacts if c['phone'])} ke saath number hai")
    else:
        return False
    return True
