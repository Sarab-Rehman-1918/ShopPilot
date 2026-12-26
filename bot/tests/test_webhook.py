"""Tests for bot/webhook.py and bot/whatsapp.py with a FAKE WhatsApp: nothing is sent to Meta.
Run from the repo root:   py -m pytest bot/tests"""
import asyncio
import hashlib
import hmac
import importlib
import itertools
import json
import logging
import sys

import httpx
import pytest
from fastapi.testclient import TestClient

PHONE = "923001234567"
OUT = itertools.count(1)                                   # a new id for every message, as Meta does


class FakeMeta:
    """Answers like graph.facebook.com and remembers what the bot sent."""

    def __init__(self):
        self.sent, self.ids, self.uploads, self.fail = [], [], [], False
        self.read = []                                     # messages that got blue ticks
        self.fail_to = None                                # this phone cannot be reached
        self.media_url = "https://lookaside.fbsbx.com/file"

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer token"
        if self.fail:
            return httpx.Response(400, json={"error": {"code": 131030, "message": "private " + PHONE}})
        path = request.url.path
        if path.endswith("/messages"):
            body = json.loads(request.content)
            if body.get("status") == "read":               # blue ticks: free, not a message
                self.read.append(body["message_id"])
                return httpx.Response(200, json={"success": True})
            if body["to"] == self.fail_to:
                return httpx.Response(400, json={"error": {"code": 131026}})
            self.sent.append(body)
            self.ids.append(f"wamid.OUT{next(OUT)}")
            return httpx.Response(200, json={"messages": [{"id": self.ids[-1]}]})
        if path.endswith("/media"):
            self.uploads.append(request.content)
            return httpx.Response(200, json={"id": "MEDIA1"})
        if request.url.host == "lookaside.fbsbx.com":
            return httpx.Response(200, content=b"x" * 3000)
        return httpx.Response(200, json={"url": self.media_url, "mime_type": "audio/ogg; codecs=opus"})


def start(monkeypatch, test_mode=""):
    for k, v in {"WA_VERIFY_TOKEN": "v", "WA_APP_SECRET": "secret", "WA_ACCESS_TOKEN": "token",
                 "WA_PHONE_NUMBER_ID": "111", "BOT_TEST_MODE": test_mode, "DATABASE_URL": ""}.items():
        monkeypatch.setenv(k, v)
    meta = FakeMeta()
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(meta), **kw))
    sys.modules.pop("bot.webhook", None)
    return TestClient(importlib.import_module("bot.webhook").app), meta


@pytest.fixture
def bot(monkeypatch):
    yield start(monkeypatch)
    sys.modules.pop("bot.webhook", None)


@pytest.fixture
def phone_test(monkeypatch):
    yield start(monkeypatch, "1")
    sys.modules.pop("bot.webhook", None)


def post(client, *messages, number="111"):
    body = json.dumps({"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": number}, "messages": list(messages)}}]}]}).encode()
    sig = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    r = client.post("/webhook", content=body, headers={"X-Hub-Signature-256": sig})
    assert r.status_code == 200


def message(kind, content, id="wamid.1", **more):
    return {"id": id, "from": PHONE, "type": kind, kind: content, **more}


def texts(meta):
    return [m["text"]["body"] for m in meta.sent if m["type"] == "text"]


def test_text_gets_one_answer_even_if_sent_twice(bot):
    client, meta = bot
    post(client, message("text", {"body": "2 charger"}))
    post(client, message("text", {"body": "2 charger"}))
    assert len(meta.sent) == 1 and meta.sent[0]["to"] == PHONE and "kis customer" in texts(meta)[0]


def test_no_answer_to_stickers_thanks_stop_or_another_number(bot):
    client, meta = bot
    post(client, message("sticker", {"id": "S"}, "a"), message("text", {"body": "Shukriya!"}, "b"),
         message("text", {"body": "STOP"}, "c"))
    post(client, message("text", {"body": "2 charger"}, "d"), number="999")
    assert meta.sent == []


def test_a_broken_message_does_not_stop_the_next_one(bot):
    client, meta = bot
    post(client, message("text", None, "a"), message("text", {"body": "2 charger"}, "b"))
    assert "masla" in texts(meta)[0] and "kis customer" in texts(meta)[1]


def test_bill_words_do_nothing_without_test_mode(bot):
    client, meta = bot
    post(client, message("text", {"body": "test bill"}))
    assert meta.uploads == [] and "kis customer" in texts(meta)[0]


def test_sample_bill_with_buttons(phone_test, monkeypatch):
    client, meta = phone_test
    monkeypatch.setattr(sys.modules["bot.webhook"], "_sample_pdf", lambda: b"%PDF-fake")
    post(client, message("text", {"body": "Test bill"}))
    assert b"%PDF-fake" in meta.uploads[0]
    sent = meta.sent[0]["interactive"]
    assert sent["header"]["document"] == {"id": "MEDIA1", "filename": "test_bill.pdf"}
    assert [b["reply"] for b in sent["action"]["buttons"]] == [
        {"id": "CONFIRM:0", "title": "Confirm"}, {"id": "CHANGE:0", "title": "Change"}]


def phone_testh_kinds_of_button_taps(phone_test):
    client, meta = phone_test
    post(client, message("interactive", {"type": "button_reply", "button_reply": {"id": "CONFIRM:1"}}, "a"),
         message("button", {"payload": "PAID:7", "text": "Paid"}, "b"))
    assert texts(meta) == ["TEST: button mila: CONFIRM", "TEST: button mila: PAID"]


def test_voice_note_and_contacts(phone_test):
    client, meta = phone_test
    post(client, message("audio", {"id": "A1", "voice": True}, "a"),
         message("contacts", [{"name": {"formatted_name": "Ali"}, "phones": [{"phone": "0300-1234567"}]},
                              {"name": {"formatted_name": "Sana"}}], "b"))
    assert texts(meta) == ["TEST: file mil gayi: audio/ogg, 3 KB", "TEST: 2 contact mile, 1 ke saath number hai"]


def test_reading_details(bot):
    read = sys.modules["bot.webhook"].read_message
    m = read(message("contacts", [{"name": {"formatted_name": "Ali"}, "phones": [{"phone": "0300-1234567"}]}],
                     context={"forwarded": True}))
    assert m.contacts == [{"name": "Ali", "phone": "+923001234567"}] and m.forwarded
    assert read(message("button", {"payload": "HACK:1"})).button is None


def test_template_shape_and_token_only_goes_to_meta(bot):
    from bot import whatsapp
    _, meta = bot
    asyncio.run(whatsapp.send_template("+" + PHONE, "invoice_pdf", ["Sana", "ABC", "500", "Bank\n12", "8 Dec"],
                                       ref_id=12, media_id="M", filename="b.pdf"))
    parts = meta.sent[0]["template"]["components"]
    assert [p["type"] for p in parts] == ["header", "body", "button", "button"]
    assert parts[1]["parameters"][3]["text"] == "Bank 12"
    assert parts[3] == {"type": "button", "sub_type": "quick_reply", "index": "1",
                        "parameters": [{"type": "payload", "payload": "CHANGE:12"}]}
    meta.media_url = "https://evil.example/fbsbx.com"
    with pytest.raises(whatsapp.WhatsAppError):
        asyncio.run(whatsapp.download_media("A1"))


def test_log_has_no_phone_or_text(bot, monkeypatch, caplog, capsys):
    client, meta = bot
    logger = logging.getLogger("uvicorn.error")            # the database tests' migrations switch loggers off
    monkeypatch.setattr(logger, "disabled", False)
    monkeypatch.setattr(logger, "propagate", True)
    meta.fail = True
    with caplog.at_level(logging.INFO):
        post(client, message("text", {"body": "Bilal ke liye 2 charger"}))
    out = caplog.text + "".join(capsys.readouterr())
    assert "131030" in out and PHONE not in out and "Bilal" not in out


def test_database_stops_duplicates_after_a_restart(client, monkeypatch):
    """Needs PostgreSQL (Ali's test database); runs on GitHub."""
    import os
    from sqlalchemy import create_engine, text
    url = os.environ["DATABASE_URL"]
    for restart in range(2):                               # a new copy of the bot each time: memory is empty
        web, meta = start(monkeypatch)
        monkeypatch.setenv("DATABASE_URL", url)
        post(web, message("text", {"body": "2 charger"}, "wamid.RESTART"))
        answer = meta.ids[0] if restart == 0 else answer
        assert len(meta.sent) == (1 if restart == 0 else 0)
    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT direction, counterpart_phone, message_type FROM message_log "
                                 "WHERE wa_message_id IN ('wamid.RESTART', :a) ORDER BY id"), {"a": answer}).all()
    engine.dispose()
    assert [tuple(r) for r in rows] == [("in", "+" + PHONE, "text"), ("out", "+" + PHONE, "text")]
    sys.modules.pop("bot.webhook", None)
