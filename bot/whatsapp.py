"""
bot/whatsapp.py - everything the bot SENDS to WhatsApp, and the download of files people send us.
Owner: Sarab (WBS task "WhatsApp connection", Week 2).

Every send function returns WhatsApp's message id (wamid...). If WhatsApp refuses, it raises WhatsAppError.

    from bot.whatsapp import send_text, upload_pdf, send_pdf_buttons, send_template, download_media

    wamid = await send_text("923001234567", "Salam")
    media = await upload_pdf(pdf_bytes, "bill_12.pdf")
    # person wrote to the bot in the last 24 hours:
    wamid = await send_pdf_buttons(phone, media, "bill_12.pdf", "Aap ka bill", ["CONFIRM", "CHANGE"], bill_id=12)
    # any time, but only after Meta approves the template:
    wamid = await send_template(phone, "invoice_pdf", ["Sana", "ABC Traders", "500", "JazzCash ...", "8 Dec, 6 pm"],
                                ref_id=12, media_id=media, filename="bill_12.pdf")

Privacy (security/CHECKLIST.md, S2): never print a phone number, a message text or Meta's answer.
"""
import os
from urllib.parse import urlparse

import httpx

from bot.messages import BUTTONS, LIMITS, TEMPLATES, fit

MAX_DOWNLOAD_BYTES = 16 * 1024 * 1024                      # WhatsApp's own limit for voice notes
MEDIA_HOSTS = ("fbsbx.com", "facebook.com", "fbcdn.net", "whatsapp.net")   # our token goes only to Meta


class WhatsAppError(Exception):
    """WhatsApp said no, or could not be reached. Holds only numbers, so it is safe to log."""

    def __init__(self, status: int, code: int | None = None):
        self.status, self.code = status, code
        super().__init__(f"WhatsApp error: http {status}, code {code}")


def _graph() -> str:
    return "https://graph.facebook.com/" + (os.environ.get("WA_GRAPH_VERSION") or "v25.0")


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ['WA_ACCESS_TOKEN']}"}


def _check(r: httpx.Response) -> dict:
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or not isinstance(data, dict):
        error = data.get("error") if isinstance(data, dict) else None
        raise WhatsAppError(r.status_code, error.get("code") if isinstance(error, dict) else None)
    return data


async def _request(method: str, path: str, **kwargs) -> dict:
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            return _check(await client.request(method, f"{_graph()}/{path}", headers=_headers(), **kwargs))
    except httpx.HTTPError:
        raise WhatsAppError(0) from None


async def _send(to: str, kind: str, content: dict) -> str:
    data = await _request("POST", f"{os.environ['WA_PHONE_NUMBER_ID']}/messages", json={
        "messaging_product": "whatsapp", "to": to.lstrip("+"), "type": kind, kind: content})
    try:
        return data["messages"][0]["id"]
    except (KeyError, IndexError, TypeError):
        raise WhatsAppError(200) from None


# ------------------------------------------------------------------------------- buttons
def button_id(key: str, ref_id: int) -> str:
    """The hidden text inside a button: ("CONFIRM", 12) -> "CONFIRM:12". 12 is the bill (or payment) id."""
    if key not in BUTTONS:
        raise ValueError(f"unknown button {key}")
    return f"{key}:{int(ref_id)}"


def read_button_id(value: str) -> tuple[str, int] | None:
    """"CONFIRM:12" -> ("CONFIRM", 12). Anything else -> None."""
    key, _, ref = str(value or "").partition(":")
    return (key, int(ref)) if key in BUTTONS and ref.isascii() and ref.isdigit() else None


# ------------------------------------------------------------------------------- sending
async def mark_read(wamid: str) -> None:
    """Blue ticks on a message we received. Free: this is not a message."""
    await _request("POST", f"{os.environ['WA_PHONE_NUMBER_ID']}/messages", json={
        "messaging_product": "whatsapp", "status": "read", "message_id": wamid})


async def send_text(to: str, text: str) -> str:
    return await _send(to, "text", {"body": text})


async def send_buttons(to: str, text: str, buttons: list[str], ref_id: int) -> str:
    """A question with up to 3 buttons."""
    return await _send(to, "interactive", {"type": "button", "body": {"text": text}, "action": {"buttons": [
        {"type": "reply", "reply": {"id": button_id(k, ref_id), "title": BUTTONS[k]}} for k in buttons]}})


async def send_list(to: str, text: str, button: str, rows: list[tuple[str, str, str]]) -> str:
    """A menu of up to 10 choices. rows: (hidden id, title, small text)."""
    out = []
    for hidden, title, small in rows[:LIMITS["list_rows"]]:
        row = {"id": hidden, "title": fit(title, LIMITS["list_row_title"])}
        if small:
            row["description"] = fit(small, LIMITS["list_row_description"])
        out.append(row)
    return await _send(to, "interactive", {"type": "list", "body": {"text": text},
                                           "action": {"button": button, "sections": [{"rows": out}]}})


async def send_pdf(to: str, media_id: str, filename: str, caption: str) -> str:
    return await _send(to, "document", {"id": media_id, "filename": filename, "caption": caption})


async def send_pdf_buttons(to: str, media_id: str, filename: str, body: str, buttons: list[str], bill_id: int) -> str:
    """A PDF with up to 3 buttons under it. Works only within 24 hours of the person's last message."""
    return await _file_buttons(to, {"type": "document", "document": {"id": media_id, "filename": filename}}, body,
                               buttons, bill_id)


async def send_image_buttons(to: str, media_id: str, body: str, buttons: list[str], ref_id: int) -> str:
    """A picture with up to 3 buttons under it."""
    return await _file_buttons(to, {"type": "image", "image": {"id": media_id}}, body, buttons, ref_id)


async def send_image(to: str, media_id: str, caption: str) -> str:
    return await _send(to, "image", {"id": media_id, "caption": caption})


async def _file_buttons(to: str, header: dict, body: str, buttons: list[str], ref_id: int) -> str:
    if not 1 <= len(buttons) <= 3 or len(body) > LIMITS["template_body"]:
        raise ValueError("1 to 3 buttons, and a body of at most 1024 characters")
    return await _send(to, "interactive", {
        "type": "button",
        "header": header,
        "body": {"text": body},
        "action": {"buttons": [{"type": "reply", "reply": {"id": button_id(k, ref_id), "title": BUTTONS[k]}}
                               for k in buttons]},
    })


async def send_template(to: str, name: str, params: list[str], *, ref_id: int | None = None,
                        media_id: str | None = None, filename: str = "invoice.pdf") -> str:
    """Send a template from bot/messages.py. Works any time, but only after Meta has approved it.
    ref_id goes into the buttons: the bill id for invoice_pdf, the payment id for payment_check."""
    template = TEMPLATES[name]
    if len(params) != len(template["params"]):
        raise ValueError(f"{name} needs {len(template['params'])} values: {template['params']}")
    parts: list[dict] = []
    header = template["header"] or ""
    if header:
        if not media_id:
            raise ValueError(f"{name} needs a file (media_id)")
        parts.append({"type": "header", "parameters": [
            {"type": "document", "document": {"id": media_id, "filename": filename}} if header.startswith("DOCUMENT")
            else {"type": "image", "image": {"id": media_id}}]})
    # Meta refuses line breaks and long gaps inside a value.
    parts.append({"type": "body", "parameters": [{"type": "text", "text": " ".join(str(p).split())} for p in params]})
    if template["buttons"]:
        if ref_id is None:
            raise ValueError(f"{name} has buttons, so it needs ref_id")
        parts += [{"type": "button", "sub_type": "quick_reply", "index": str(i),
                   "parameters": [{"type": "payload", "payload": button_id(key, ref_id)}]}
                  for i, key in enumerate(template["buttons"])]
    return await _send(to, "template", {"name": name, "language": {"code": "ur"}, "components": parts})


# ------------------------------------------------------------------------------- files
async def upload_pdf(content: bytes, filename: str) -> str:
    return await upload_media(content, filename, "application/pdf")


async def upload_media(content: bytes, filename: str, mime: str) -> str:
    """Give WhatsApp a PDF or picture. Returns the media id that the send functions need."""
    data = await _request("POST", f"{os.environ['WA_PHONE_NUMBER_ID']}/media",
                          data={"messaging_product": "whatsapp", "type": mime},
                          files={"file": (filename, content, mime)})
    if not data.get("id"):
        raise WhatsAppError(200)
    return data["id"]


async def download_media(media_id: str) -> tuple[bytes, str]:
    """Download a voice note or picture someone sent. Returns (the file, its type such as "audio/ogg")."""
    info = await _request("GET", media_id)
    url = urlparse(str(info.get("url") or ""))
    host = url.hostname or ""
    if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in MEDIA_HOSTS):
        raise WhatsAppError(200)
    content = bytearray()
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            async with client.stream("GET", info["url"], headers=_headers()) as r:
                if r.status_code != 200:
                    raise WhatsAppError(r.status_code)
                async for piece in r.aiter_bytes():
                    content += piece
                    if len(content) > MAX_DOWNLOAD_BYTES:
                        raise WhatsAppError(413)
    except httpx.HTTPError:
        raise WhatsAppError(0) from None
    return bytes(content), str(info.get("mime_type") or "").split(";")[0]
