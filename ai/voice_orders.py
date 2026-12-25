"""
ai/voice_orders.py - a voice note from the shopkeeper becomes text the bot can use like a typed message.

    from ai.voice_orders import read_voice
    heard = read_voice(audio_bytes, mime)   # waits for the service: call it in a thread from async code
    heard.problem    # None, "too_long" or "not_clear"
    heard.text       # the words, ready for the parser; "" when there is a problem

The text then goes the same way as a typed order: Parser, Customer finder, Product matcher, draft bill
(source "whatsapp_voice"). The audio is only held in memory and never saved. It never raises for a bad
voice note, so the bot can always answer.
"""

import logging
import re
from dataclasses import dataclass

from ai.voice_to_text import VoiceError, transcribe

log = logging.getLogger("uvicorn.error")

MAX_SECONDS = 120        # same limit as VOICE_MAX_SECONDS in bot/messages.py
OPUS_RATE = 48000        # an Ogg Opus file always counts its length in 1/48000 seconds

# "Dawlance" is often written down as "Dollar" or "Dollars". Nobody orders appliances in dollars.
DAWLANCE = re.compile(r"\b(?:dollar(?:'?s|nz)?|dollance|dallance)\b|(?<!\w)(?:ڈالرز|ڈالر|ڈالنس|دولنس|دولنز)(?!\w)", re.I)


@dataclass
class Heard:
    text: str = ""
    problem: str | None = None      # None, "too_long" or "not_clear"
    service: str | None = None      # which service heard it


def ogg_seconds(audio: bytes) -> float | None:
    """Length of a WhatsApp voice note (Ogg Opus), read from its last page. None for other files."""
    if not audio.startswith(b"OggS") or b"OpusHead" not in audio[:200]:
        return None
    last = audio.rfind(b"OggS")
    position = audio[last + 6:last + 14]
    if len(position) < 8:
        return None
    return int.from_bytes(position, "little", signed=True) / OPUS_RATE


def read_voice(audio: bytes, mime: str = "audio/ogg", max_seconds: int = MAX_SECONDS) -> Heard:
    seconds = ogg_seconds(audio)
    if seconds is not None and seconds > max_seconds:
        return Heard(problem="too_long")            # checked before any paid service is called
    try:
        result = transcribe(audio, mime)
    except VoiceError as e:
        # Only the services' names and error codes: never what was said.
        log.warning("voice: no text (%s)", re.sub(r"\s+", " ", str(e))[:200])
        return Heard(problem="not_clear")
    if not re.search(r"\w", result.text):
        return Heard(problem="not_clear", service=result.service)
    return Heard(text=DAWLANCE.sub("Dawlance", result.text), service=result.service)
