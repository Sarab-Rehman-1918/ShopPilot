"""Tests for ai/voice_orders.py and the comparison in ai/eval_voice_orders.py. No service is called."""

import pytest

from ai import voice_orders
from ai.eval_voice_orders import check
from ai.parser_schema import OrderItem, ParsedMessage
from ai.product_matcher import Product
from ai.voice_to_text import Transcript, VoiceError


def ogg(seconds: float) -> bytes:
    page = b"OggS\x00\x00" + (0).to_bytes(8, "little") + b"\x00" * 14 + b"OpusHead"
    return page + b"sound" * 20 + b"OggS\x00\x04" + int(seconds * 48000).to_bytes(8, "little") + b"\x00" * 20


@pytest.fixture
def heard(monkeypatch):
    calls = []

    def set_answer(answer):
        def fake(audio, mime):
            calls.append(mime)
            if isinstance(answer, Exception):
                raise answer
            return Transcript(answer, "gemini")
        monkeypatch.setattr(voice_orders, "transcribe", fake)
        return calls
    return set_answer


def test_text_comes_back(heard):
    heard("Kamran ke liye 2 AC")
    r = voice_orders.read_voice(ogg(8))
    assert (r.text, r.problem, r.service) == ("Kamran ke liye 2 AC", None, "gemini")


def test_length_is_read_from_the_file():
    assert voice_orders.ogg_seconds(ogg(12.5)) == 12.5
    assert voice_orders.ogg_seconds(b"ID3 an mp3 file") is None


def test_too_long_is_refused_before_a_service_is_called(heard):
    calls = heard("anything")
    assert voice_orders.read_voice(ogg(121)).problem == "too_long"
    assert calls == []
    assert voice_orders.read_voice(ogg(119)).problem is None


@pytest.mark.parametrize("answer", [VoiceError("both services failed"), "...", " - "])
def test_unclear_voice_note_does_not_raise(heard, answer):
    heard(answer)
    r = voice_orders.read_voice(ogg(3))
    assert r.problem == "not_clear" and r.text == ""


def test_what_was_said_is_never_logged(heard, caplog):
    heard("Kamran ke liye 2 AC")
    voice_orders.read_voice(ogg(3))
    assert "Kamran" not in caplog.text


FAN = Product(id=1, display_name="Gree GFN-AC100MW Electric Fan", brand="Gree", model="GFN-AC100MW",
              category="Electric Fan")


@pytest.mark.parametrize("quantity, payment, want, right", [
    (2, "cash", {"payment": "cash", "items": [{"quantity": 2, "match": FAN.display_name}]}, True),
    (2, "cash", {"payment": "cash", "items": [{"quantity": 3, "match": FAN.display_name}]}, False),
    (2, None, {"payment": "credit", "items": [{"quantity": 2, "match": FAN.display_name}]}, False),
    (2, None, {"payment": None, "items": [{"quantity": 2, "ask": True}]}, False),
    (2, None, {"payment": None, "items": []}, False),
])
def test_check_compares_products_quantities_and_payment(quantity, payment, want, right):
    item = OrderItem(text="fan", item="fan", brand="Gree", model="GFN-AC100MW", quantity=quantity)
    parsed = ParsedMessage(intent="order", payment=payment, items=[item])
    assert check(parsed, want, [FAN])["right"] is right


@pytest.mark.parametrize("said, text", [
    ("do Dollars hand blender", "do Dawlance hand blender"),
    ("2 Dollar airfryer 6321", "2 Dawlance airfryer 6321"),
    ("ایک ڈالرز مائیکرو ویو", "ایک Dawlance مائیکرو ویو"),
    ("ek Dawlance fridge", "ek Dawlance fridge"),
])
def test_dawlance_heard_as_dollars(heard, said, text):
    heard(said)
    assert voice_orders.read_voice(ogg(3)).text == text
