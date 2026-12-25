"""Parser tests that need no API key: Gemini is replaced by a fake client.
Run from the repo root:  py -m pytest ai/tests"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ai import parser  # noqa: E402
from ai.eval_parser import compare, score  # noqa: E402
from ai.parser_schema import Intent  # noqa: E402

EXAMPLES = json.loads((ROOT / "ai" / "parser_examples.json").read_text(encoding="utf-8"))["examples"]


class FakeClient:
    """Answers with the given texts in turn and remembers every request."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []
        self.interactions = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(output_text=answer)


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(parser, "WAIT_SECONDS", 0)


def test_good_answer_becomes_parsed_message():
    ex = EXAMPLES[0]
    client = FakeClient(json.dumps(ex["expected"]))
    got = parser.parse_message(ex["message"], client=client)
    assert got.model_dump(mode="json") == ex["expected"]


def test_request_uses_structured_output_and_is_not_stored():
    client = FakeClient(json.dumps(EXAMPLES[0]["expected"]))
    parser.parse_message("Kamran ka khata", client=client, model="test-model")
    call = client.calls[0]
    assert call["model"] == "test-model"
    assert call["input"] == "Kamran ka khata"
    assert call["store"] is False
    assert call["response_format"]["mime_type"] == "application/json"
    assert call["response_format"]["schema"] == parser.response_schema()


def test_default_model_is_flash_lite(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    client = FakeClient(json.dumps(EXAMPLES[0]["expected"]))
    parser.parse_message("x", client=client)
    assert "flash-lite" in client.calls[0]["model"]


def test_schema_has_no_refs_or_titles():
    text = json.dumps(parser.response_schema())
    assert "$ref" not in text and "$defs" not in text and '"title"' not in text
    assert '"order"' in text and '"dozen"' in text  # enums are inlined


def test_prompt_holds_every_example():
    prompt = parser.system_prompt()
    for ex in EXAMPLES:
        assert ex["message"] in prompt


def test_bad_answer_is_tried_again():
    good = json.dumps(EXAMPLES[1]["expected"])
    client = FakeClient('{"intent": "order", "items": "not a list"}', good)
    got = parser.parse_message(EXAMPLES[1]["message"], client=client)
    assert got.model_dump(mode="json") == EXAMPLES[1]["expected"]
    assert len(client.calls) == 2


def test_network_error_is_tried_again():
    client = FakeClient(ConnectionError("busy"), json.dumps(EXAMPLES[2]["expected"]))
    assert parser.parse_message(EXAMPLES[2]["message"], client=client).intent == Intent.ORDER


def test_gives_up_with_parser_error():
    client = FakeClient("not json", "not json", "not json")
    with pytest.raises(parser.ParserError):
        parser.parse_message("2 Gree AC", client=client)
    assert len(client.calls) == parser.TRIES


def test_empty_message_needs_no_call():
    client = FakeClient()
    assert parser.parse_message("   ", client=client).intent == Intent.UNKNOWN
    assert client.calls == []


def test_clean_drops_items_from_khata_and_blank_strings():
    answer = {"intent": "khata_query", "customer_name": " ", "payment": None, "note": "",
              "items": [{"text": "x", "item": "ac", "brand": None, "model": None, "details": [],
                         "quantity": 1, "unit": None}]}
    got = parser.parse_message("Kamran ka khata", client=FakeClient(json.dumps(answer)))
    assert got.items == [] and got.customer_name is None and got.note is None


def test_compare_ignores_case_and_detail_order():
    want = EXAMPLES[0]["expected"]
    got = json.loads(json.dumps(want))
    got["customer_name"] = "kamran"
    got["items"][0]["details"] = list(reversed(got["items"][0]["details"]))
    assert compare(got, want)["all_right"]


def test_compare_and_score_count_mistakes():
    want = EXAMPLES[1]["expected"]  # two items
    got = json.loads(json.dumps(want))
    got["items"][1]["quantity"] = 5
    got["items"] = got["items"][:2]
    r = compare(got, want)
    assert not r["all_right"] and r["items"][0]["quantity"] and not r["items"][1]["quantity"]
    table = score([r])
    assert table["messages fully right"] == 0 and table["items fully right"] == 0.5


def test_every_key_is_required():
    schema = parser.response_schema()
    assert set(schema["required"]) == set(schema["properties"])
    item = schema["properties"]["items"]["items"]
    assert set(item["required"]) == set(item["properties"])


def _cleaned(message, **fields):
    from ai.parser import clean
    from ai.parser_schema import ParsedMessage
    item = {"text": message, "item": "x", **fields}
    return clean(ParsedMessage.model_validate({"intent": "order", "items": [item]}), message).items[0]


@pytest.mark.parametrize("message, quantity, unit, want", [
    ("aadha darjan pankhe", 6, "dozen", (6, None)), ("half a dozen irons", 1, "dozen", (6, None)),
    ("ڈیڑھ درجن پنکھے", 1, "dozen", (18, None)), ("dhai darjan istri", 3, "dozen", (30, None)),
    ("2 darjan pankhe", 2, "dozen", (2, "dozen")), ("dedh ton AC", 1, None, (1, None)),
])
def test_part_dozens_are_counted_in_pieces(message, quantity, unit, want):
    got = _cleaned(message, quantity=quantity, unit=unit)
    assert (got.quantity, got.unit and got.unit.value) == want


@pytest.mark.parametrize("message, details, want", [
    ("14 kg washing machine", ["10 kg"], ["14 kg"]), ("۱۴ کلو واشنگ مشین", ["10 kg"], ["14 kg"]),
    ("das kilo washing machine", ["10 kg"], ["10 kg"]), ("55 inch LED", ["55 inch"], ["55 inch"]),
    ("43\" LED", ["55 inch"], ["43 inch"]), ("dedh ton inverter", ["1.5 ton", "inverter"], ["1.5 ton", "inverter"]),
    ("pachpan inch LED", ["55 inch"], ["55 inch"]),
])
def test_a_size_is_the_one_in_the_message(message, details, want):
    assert _cleaned(message, details=details).details == want


def test_the_word_null_is_nothing():
    got = _cleaned("2 istri", brand="null", model="None")
    assert got.brand is None and got.model is None


@pytest.mark.parametrize("message, quantity, want", [
    ("do ton Gree AC", 2, 1), ("دو ٹن اے سی", 2, 1), ("4 ton cabinet AC", 4, 1),
    ("do do ton AC", 2, 2), ("2 Gree do ton AC", 2, 2), ("do ton AC 2 adad", 2, 2), ("دو عدد دو ٹن اے سی", 2, 2),
    ("3 Gree do ton AC", 3, 3), ("2 dedh ton AC", 2, 2),
])
def test_tons_are_not_the_quantity(message, quantity, want):
    assert _cleaned(message, quantity=quantity).quantity == want
