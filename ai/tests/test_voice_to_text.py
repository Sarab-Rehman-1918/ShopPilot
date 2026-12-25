"""Voice to text tests with fake services, no API keys needed. Run from the repo root:  py -m pytest ai/tests"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai import voice_to_text as v  # noqa: E402

AUDIO = b"OggS fake voice note"


class Service:
    """Gives the answers in turn (an Exception is raised) and remembers what it was sent."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.sent = []

    def __call__(self, audio, mime):
        self.sent.append((audio, mime))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(v, "WAIT_SECONDS", 0)


def test_order_of_services():
    assert [name for name, _ in v.SERVICES] == ["gemini", "groq"]


def use(monkeypatch, gemini, groq):
    monkeypatch.setattr(v, "SERVICES", [("gemini", gemini), ("groq", groq)])


def test_gemini_first(monkeypatch):
    gemini, groq = Service("Kamran bhai 2 set Gree AC"), Service()
    use(monkeypatch, gemini, groq)
    r = v.transcribe(AUDIO, "audio/ogg; codecs=opus")
    assert (r.text, r.service) == ("Kamran bhai 2 set Gree AC", "gemini")
    assert gemini.sent == [(AUDIO, "audio/ogg")] and groq.sent == []


def test_gemini_retried_once_then_works(monkeypatch):
    gemini = Service(ConnectionError("busy"), "ek Dawlance fridge")
    use(monkeypatch, gemini, Service())
    assert v.transcribe(AUDIO).service == "gemini" and len(gemini.sent) == 2


def test_backup_after_gemini_fails_twice(monkeypatch):
    gemini, groq = Service(ConnectionError("down"), v.VoiceError("Gemini error 429")), Service("TCL 55 inch LED")
    use(monkeypatch, gemini, groq)
    r = v.transcribe(AUDIO)
    assert (r.text, r.service) == ("TCL 55 inch LED", "groq")


def test_missing_key_goes_straight_to_backup(monkeypatch):
    gemini, groq = Service(v.VoiceError("GEMINI_API_KEY is not set")), Service("geyser")
    use(monkeypatch, gemini, groq)
    assert v.transcribe(AUDIO).service == "groq" and len(gemini.sent) == 1


def test_empty_text_counts_as_failure_and_spaces_are_tidied(monkeypatch):
    use(monkeypatch, Service("  ", ""), Service("  2   Gree\n AC "))
    assert v.transcribe(AUDIO).text == "2 Gree AC"


def test_all_fail(monkeypatch):
    use(monkeypatch, Service(ConnectionError("a"), ConnectionError("b")), Service("", TimeoutError("c")))
    with pytest.raises(v.VoiceError) as e:
        v.transcribe(AUDIO)
    assert "gemini" in str(e.value) and "groq" in str(e.value)


def test_empty_and_too_big_are_refused(monkeypatch):
    gemini = Service()
    use(monkeypatch, gemini, Service())
    with pytest.raises(v.VoiceError):
        v.transcribe(b"")
    with pytest.raises(v.VoiceError):
        v.transcribe(b"x" * (v.MAX_BYTES + 1))
    assert gemini.sent == []


def test_file_is_deleted_after_success(monkeypatch, tmp_path):
    gemini = Service("ek pankha")
    use(monkeypatch, gemini, Service())
    f = tmp_path / "note.ogg"
    f.write_bytes(AUDIO)
    assert v.transcribe_file(f).text == "ek pankha"
    assert not f.exists() and gemini.sent == [(AUDIO, "audio/ogg")]


def test_file_is_deleted_after_failure(monkeypatch, tmp_path):
    use(monkeypatch, Service("", ""), Service("", ""))
    f = tmp_path / "note.m4a"
    f.write_bytes(AUDIO)
    with pytest.raises(v.VoiceError):
        v.transcribe_file(f)
    assert not f.exists()


def test_groq_request_shape(monkeypatch):
    seen = {}

    def fake_post(url, headers, data, files, timeout):
        seen.update(url=url, headers=headers, data=data, files=files)
        return type("R", (), {"status_code": 200, "json": lambda self: {"text": "do AC"}, "text": ""})()

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_WHISPER_MODEL", raising=False)
    monkeypatch.setattr(v.httpx, "post", fake_post)
    assert v._groq(AUDIO, "audio/ogg") == "do AC"
    assert seen["url"] == v.GROQ_URL and seen["headers"]["Authorization"] == "Bearer test-key"
    assert seen["data"]["model"] == "whisper-large-v3"
    assert seen["data"]["language"] == "ur"
    assert seen["files"]["file"] == ("voice.ogg", AUDIO, "audio/ogg")


def test_prompt_fits_groq_limit():
    assert len(v.WHISPER_PROMPT.split()) < 100   # well under 224 tokens


def test_gemini_client_stays_alive_during_the_call(monkeypatch):
    """The real client closes itself when nothing refers to it any more."""
    import gc
    import weakref
    from types import SimpleNamespace

    from google import genai

    seen = {}

    class FakeGenai:
        def __init__(self, http_options):
            assert 0 < http_options["timeout"] <= 30_000     # milliseconds
            assert http_options["retry_options"]["attempts"] == 1
            me = weakref.ref(self)

            def create(**kwargs):
                gc.collect()
                assert me() is not None, "client was closed before the call"
                seen.update(kwargs)
                return SimpleNamespace(output_text="ek geyser")

            self.interactions = SimpleNamespace(create=create)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(genai, "Client", FakeGenai)
    assert v._gemini(AUDIO, "audio/ogg") == "ek geyser"
    assert seen["store"] is False and seen["input"][1]["mime_type"] == "audio/ogg"


def test_prompts_hold_nothing_that_could_become_a_bill_line():
    """A service can repeat its prompt when the note is noisy, so no digits (codes, sizes, quantities)."""
    assert not any(c.isdigit() for c in v.GEMINI_PROMPT + v.WHISPER_PROMPT)


def test_over_the_limit_goes_straight_to_the_backup(monkeypatch):
    tries = []

    def busy(audio, mime):
        tries.append("gemini")
        error = RuntimeError("too many requests")
        error.status_code = 429
        raise error

    monkeypatch.setattr(v, "SERVICES", [("gemini", busy), ("groq", lambda audio, mime: "ek geyser")])
    monkeypatch.setattr(v.time, "sleep", lambda s: pytest.fail("must not wait"))
    assert v.transcribe(AUDIO).service == "groq" and tries == ["gemini"]
