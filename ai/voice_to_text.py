"""
ai/voice_to_text.py - turns a WhatsApp voice note into text for the parser.

    from ai.voice_to_text import transcribe, transcribe_file
    result = transcribe(audio_bytes, mime="audio/ogg")   # result.text, result.service
    result = transcribe_file("/tmp/note.ogg")             # same, then the file is deleted

Gemini audio first. If it fails twice (network, empty text) or is over its limit,
Groq Whisper is the backup.
transcribe_file() always deletes the audio file afterwards, whether the text came back or not.

Needs GEMINI_API_KEY and GROQ_API_KEY (backup). Model names can be changed with
GEMINI_AUDIO_MODEL and GROQ_WHISPER_MODEL.
"""

import base64
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3"
LANGUAGE = "ur"                # without it Whisper sometimes writes Urdu speech in Hindi script
GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_BYTES = 20 * 1024 * 1024   # the smaller of the two services' limits for one request
TRIES = 2                      # tries per service before moving to the next one
WAIT_SECONDS = 1.0             # wait after a failed try; doubles each time
TIMEOUT_SECONDS = 20.0         # per try, so the shopkeeper is not left waiting

# No model codes, quantities or sample orders in these prompts: in a noisy note the service can write them
# down as if they had been said, and they would end up on a bill.
WHISPER_PROMPT = "Dukaan ka order, Urdu mein. Dawlance, Gree, TCL, EcoStar, Super Asia. AC, fridge, geyser, udhaar."
GEMINI_PROMPT = ("Write down exactly what is said in this voice note, in the language and script it is "
                 "spoken in. It is an order for a home appliance shop, often recorded in a noisy market: write "
                 "only the words of the main speaker, who is closest and loudest, and leave out other voices. "
                 "Common brands are Dawlance, Gree, TCL, EcoStar and Super Asia. Write model codes the way they "
                 "are spelled out. Never add a word, name or code that is not said. Answer with the words only.")

MIME_BY_SUFFIX = {".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
                  ".m4a": "audio/mp4", ".wav": "audio/wav", ".webm": "audio/webm", ".amr": "audio/amr"}


class VoiceError(RuntimeError):
    """No service could turn the voice note into text."""

    status_code: int | None = None      # the service's HTTP error, if that was the reason


@dataclass
class Transcript:
    text: str
    service: str        # "gemini" or "groq"


def _groq(audio: bytes, mime: str) -> str:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise VoiceError("GROQ_API_KEY is not set")
    ext = next((s for s, m in MIME_BY_SUFFIX.items() if m == mime), ".ogg")
    r = httpx.post(
        GROQ_URL,
        headers={"Authorization": f"Bearer {key}"},
        data={"model": os.environ.get("GROQ_WHISPER_MODEL", GROQ_MODEL), "response_format": "json",
              "language": LANGUAGE, "temperature": "0", "prompt": WHISPER_PROMPT},
        files={"file": (f"voice{ext}", audio, mime)},
        timeout=TIMEOUT_SECONDS,
    )
    if r.status_code != 200:
        error = VoiceError(f"Groq error {r.status_code}: {r.text[:200]}")
        error.status_code = r.status_code
        raise error
    return r.json().get("text") or ""


def _gemini(audio: bytes, mime: str) -> str:
    if not os.environ.get("GEMINI_API_KEY"):
        raise VoiceError("GEMINI_API_KEY is not set")
    from google import genai  # imported here so Groq works without the SDK

    # Keep the client in a variable: an unreferenced client closes before the call ends.
    client = genai.Client(http_options={"timeout": int(TIMEOUT_SECONDS * 1000),
                                        "retry_options": {"attempts": 1}})   # transcribe() does the retries
    interaction = client.interactions.create(
        model=os.environ.get("GEMINI_AUDIO_MODEL", GEMINI_MODEL),
        input=[{"type": "text", "text": GEMINI_PROMPT},
               {"type": "audio", "data": base64.b64encode(audio).decode("ascii"), "mime_type": mime}],
        generation_config={"temperature": 0},
        store=False,  # do not keep the customer's voice on Google's side
    )
    return interaction.output_text or ""


SERVICES = [("gemini", _gemini), ("groq", _groq)]   # tried in this order


def transcribe(audio: bytes, mime: str = "audio/ogg") -> Transcript:
    """Voice note bytes -> text. Tries each service TRIES times, in order. Raises VoiceError."""
    if not audio:
        raise VoiceError("the voice note is empty")
    if len(audio) > MAX_BYTES:
        raise VoiceError(f"the voice note is too big ({len(audio) // (1024 * 1024)} MB)")
    mime = mime.split(";")[0].strip() or "audio/ogg"   # WhatsApp sends "audio/ogg; codecs=opus"

    problems = []
    for name, service in SERVICES:
        wait = WAIT_SECONDS
        for attempt in range(TRIES):
            try:
                text = " ".join(service(audio, mime).split())
                if text:
                    return Transcript(text, name)
                problems.append(f"{name}: empty text")
            except Exception as e:  # network error, rate limit, missing key, bad answer
                problems.append(f"{name}: {e}")
                if isinstance(e, VoiceError) and "is not set" in str(e):
                    break           # no key: trying again will not help
                if getattr(e, "status_code", None) == 429:
                    break           # over the limit for this minute: the next service is faster than waiting
            if attempt < TRIES - 1:
                time.sleep(wait)
                wait *= 2
    raise VoiceError("; ".join(problems))


def transcribe_file(path: str | Path, mime: str | None = None) -> Transcript:
    """Like transcribe() for an audio file on disk. The file is deleted afterwards in every case."""
    path = Path(path)
    try:
        audio = path.read_bytes()
        return transcribe(audio, mime or MIME_BY_SUFFIX.get(path.suffix.lower(), "audio/ogg"))
    finally:
        path.unlink(missing_ok=True)
