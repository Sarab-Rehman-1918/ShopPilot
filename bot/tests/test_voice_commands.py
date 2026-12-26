"""Voice orders and chat commands over WhatsApp: Abbas's ai/voice_orders.py and ai/chat_commands.py in the bot.
Real: his command answers and Ali's database. Fake: WhatsApp, Gemini and the voice service.
Run from the repo root:   py -m pytest bot/tests"""
import pytest

from ai import voice_orders
from ai.parser_schema import ParsedMessage
from ai.voice_to_text import Transcript, VoiceError
from bot.tests import test_order_flow
from bot.tests.test_confirm_change import bill_row, invoice, shop, tap  # noqa: F401
from bot.tests.test_order_flow import BILAL, FAN, OWNER, SANA, phone  # noqa: F401
from bot.tests.test_webhook import texts

COMMANDS = {
    "Bilal ka khata": ParsedMessage(intent="khata_query", customer_name="Bilal"),
    "Alpha FN-100 ka stock": ParsedMessage(intent="stock_query", items=[FAN]),
    "Bilal ka order deliver": ParsedMessage(intent="mark_delivered", customer_name="Bilal"),
}


@pytest.fixture
def bot(shop, monkeypatch):  # noqa: F811
    """bot.say_voice(sender, words): a voice note in which these words are said."""
    from bot import whatsapp
    for words, parsed in COMMANDS.items():
        monkeypatch.setitem(test_order_flow.PARSER, words, parsed)
    said = {}

    async def download(media_id):
        return said["audio"], "audio/ogg"

    def transcribe(audio, mime):
        said["calls"] = said.get("calls", 0) + 1
        if not said["words"]:
            raise VoiceError("nothing heard")
        return Transcript(said["words"], "gemini")

    def say_voice(sender, words, audio=b"voice", **more):
        said.update(words=words, audio=audio, calls=0)
        shop.raw(sender, "audio", {"id": "VOICE", "mime_type": "audio/ogg; codecs=opus", "voice": True}, **more)
        return said["calls"]

    monkeypatch.setattr(whatsapp, "download_media", download)
    monkeypatch.setattr(voice_orders, "transcribe", transcribe)
    shop.say_voice = say_voice
    return shop


def test_forwarded_voice_order_then_typed_name(bot):
    bot.say_voice(OWNER, "2 Alpha FN-100", context={"forwarded": True})
    bot.send(OWNER, "Bilal")
    assert len(bot.to(BILAL)) == 1
    order = bot.sql("SELECT source, order_text FROM orders ORDER BY id DESC LIMIT 1")[0]
    assert tuple(order) == ("whatsapp_voice", "2 Alpha FN-100")


def test_name_can_be_spoken_and_own_voice_order_with_name_goes_at_once(bot):
    bot.send(OWNER, "2 Alpha FN-100", forwarded=True)
    bot.say_voice(OWNER, "Sana")
    assert len(bot.to(SANA)) == 1
    bot.say_voice(OWNER, "Bilal bhai 2 Alpha FN-100")
    assert len(bot.to(BILAL)) == 1


def test_a_second_voice_order_in_urdu_script_is_not_taken_for_a_name(bot, monkeypatch):
    """Seen on a real phone: "do Alpha FN hundred fan" came as Urdu words without digits."""
    urdu = "دو الفا ایف این ہنڈرڈ فین"
    monkeypatch.setitem(test_order_flow.PARSER, urdu, test_order_flow.PARSER["2 Alpha FN-100"])
    bot.send(OWNER, "1 Beta 140A")
    bot.say_voice(OWNER, urdu)
    assert len(bot.meta.sent) == 1 and "chhor diya" in texts(bot.meta)[0]
    bot.send(OWNER, "Bilal")
    assert len(bot.to(BILAL)) == 1
    (line,) = bot.sql("SELECT description, quantity FROM bill_items WHERE bill_id = (SELECT max(id) FROM bills)")
    assert "FN-100" in line.description and line.quantity == 2


def test_unclear_and_too_long_voice_notes(bot):
    bot.say_voice(OWNER, "")
    assert "samajh nahi aaya" in texts(bot.meta)[0]
    long_note = b"OggS" + b"\0" * 24 + b"OpusHead" + b"OggS\0\0" + (200 * 48000).to_bytes(8, "little")
    assert bot.say_voice(OWNER, "2 Alpha FN-100", audio=long_note) == 0         # not sent to the paid service
    assert "120 second" in texts(bot.meta)[0]


def test_voice_notes_of_others_are_never_paid_for(bot):
    assert bot.say_voice(BILAL, "2 Alpha FN-100") == 0 and bot.meta.sent == []
    assert bot.say_voice("923009990088", "2 Alpha FN-100") == 0


def test_customer_can_speak_the_change(bot):
    bill, wamid = invoice(bot)
    tap(bot, BILAL, "CHANGE", bill, wamid)
    bot.say_voice(BILAL, "2 ki jagah 1")
    assert len(bot.to(BILAL)) == 1 and bill_row(bot, bill).change_count == 1


def test_khata_stock_and_delivered(bot):
    bill, wamid = invoice(bot)
    tap(bot, BILAL, "CONFIRM", bill, wamid)
    no = bill_row(bot, bill).bill_no
    bot.send(OWNER, "Bilal ka khata")
    assert "Bilal Ahmed" in texts(bot.meta)[0] and "Rs" in texts(bot.meta)[0]
    bot.say_voice(OWNER, "Alpha FN-100 ka stock")
    assert "FN-100" in texts(bot.meta)[0] and "4" in texts(bot.meta)[0]
    bot.send(OWNER, f"bill {no} deliver")
    assert bot.meta.sent == []                              # done: only blue ticks
    assert bot.sql("SELECT delivered_at FROM bills WHERE id = :b", b=bill)[0].delivered_at is not None
    bot.send(OWNER, f"bill {no} deliver")                   # a second time: he is told
    assert len(texts(bot.meta)) == 1


def test_a_command_while_an_order_waits_for_its_name(bot):
    bot.send(OWNER, "2 Alpha FN-100", forwarded=True)
    bot.send(OWNER, "Bilal ka khata")
    assert bot.to(BILAL) == [] and "Rs" in texts(bot.meta)[0]                   # answered, not billed to Bilal
    bot.send(OWNER, "Sana")
    assert len(bot.to(SANA)) == 1


def test_a_forwarded_command_or_a_customers_command_does_nothing(bot):
    bill, wamid = invoice(bot)
    tap(bot, BILAL, "CONFIRM", bill, wamid)
    bot.send(OWNER, "Bilal ka order deliver", forwarded=True)
    bot.send(BILAL, "Bilal ka order deliver")
    assert bot.meta.sent == []
    assert bot.sql("SELECT delivered_at FROM bills WHERE id = :b", b=bill)[0].delivered_at is None
