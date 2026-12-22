"""
ai/parser.py - reads one WhatsApp message (text, or a voice-note transcript) and writes down what it
says as a ParsedMessage (see parser_schema.py and PARSER_RULES.md). Gemini Flash-Lite with structured output.

    from ai.parser import parse_message
    parsed = parse_message("Kamran bhai 2 set Gree dedh ton AC, udhaar")

Needs GEMINI_API_KEY in the environment. GEMINI_MODEL changes the model (default below).
The parser never looks up products, prices, stock or customers; the Product matcher and
Customer finder do that next.
"""

import json
import os
import time
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

try:
    from ai.parser_schema import Intent, ParsedMessage
except ModuleNotFoundError:  # run from inside the ai folder
    from parser_schema import Intent, ParsedMessage

HERE = Path(__file__).resolve().parent
DEFAULT_MODEL = "gemini-3.5-flash-lite"
TRIES = 3            # one answer that breaks the schema, or one busy/failed call, is tried again
WAIT_SECONDS = 2.0   # first wait after a failed call; doubles each time

RULES = """You read ONE WhatsApp message sent to a Pakistani home appliance and electronics shop and write
down what it says. The message is in Roman Urdu, Urdu script or English, often mixed. Never invent anything.

intent: "order" (a customer's order), "khata_query" ("Kamran ka khata": balance asked),
  "stock_query" ("Gree 1.5 ton AC ka stock"), "mark_delivered" ("Kamran ka order deliver"),
  "unknown" (greeting, question, anything else).
customer_name: the name as typed WITHOUT bhai, baji, sahib, ke liye, ko, ka. A place or business name that
  tells people apart stays ("bilal hall road" -> "Bilal Hall Road", "Mirza Batteries"). Always English
  letters with capital first letters ("عمران" -> "Imran"). null if there is no name.
payment: "credit" (udhaar, ادھار, khate mein, baad mein, on credit) or "cash" (cash, naqd, نقد).
  null if not said, or if it is mixed ("aadha cash"); a mixed payment goes in note.
items: for an order every item asked for; for a stock_query the one item asked about (quantity 1);
  for khata_query, mark_delivered and unknown an empty list. For each item:
  text: the exact words of this item from the message, quantity included, copied character for character.
  item: the kind of thing in short lowercase English: ac, led tv, refrigerator, deep freezer,
    washing machine, spinner, microwave oven, built-in oven, hob, hood, dishwasher, geyser,
    water dispenser, room heater, fan, air cooler, air fryer, electric kettle, iron, steam iron. fridge/فریج -> refrigerator, LED/ایل ای ڈی -> led tv,
    microwave -> microwave oven, gyser/گیزر -> geyser, dispenser -> water dispenser, heater -> room heater,
    pankha/پنکھا -> fan, cooler -> air cooler, kettle/کیتلی -> electric kettle, istri/استری -> iron.
    If the kind is not said, use the main word as written ("1 Dawlance DWT 9560 automatic" -> "automatic").
    If the kind is said, words like automatic go in details ("automatic washing machine" -> item
    "washing machine", details ["automatic"]).
  brand: in English letters, obvious spelling fixed: dawlence/ڈاؤلینس -> Dawlance, گری -> Gree,
    ٹی سی ایل -> TCL, super asiya/سپر ایشیا -> Super Asia, ایکو اسٹار -> EcoStar. null if not said.
  model: the model code as written ("GS-18PITH11W", "55P7L", "9178", "DW 560"). A number right after a
    series name is the model ("Mega Flex 30" -> model "30", details ["Mega Flex"]). null if not said.
  details: other words that pick out the exact product, in English letters and standard form:
    ek ton -> "1 ton", dedh ton/ڈیڑھ ٹن -> "1.5 ton", do ton -> "2 ton", 55" / 55 inch / 55 انچ -> "55 inch",
    10 kilo -> "10 kg", inv/Inverter -> "inverter", series names ("Chrome Pro", "Mega Flex", "Plus"),
    types ("cabinet", "floor standing", "gas", "instant", "oil", "bedroom", "mini bar"), colours.
    Only from words in the message: never work a size or tonnage out of a model code
    ("TCL 55P7L" has no "55 inch"). Not the brand, model, kind, quantity or unit. [] if none.
  quantity: a whole number of 1 or more. Number words become numbers: ek/ایک 1, do/دو 2, teen/تین 3,
    char/چار 4, paanch/پانچ 5, chay 6, saat 7, aath 8, nau 9, das 10. 1 if there is no number.
  unit: only if the message says it: set/سیٹ -> "set", adad -> "piece", darjan/dozen -> "dozen",
    dabba -> "box", jora -> "pair", meter/gaz -> "metre". null otherwise.
note: anything useful left over, kept short and in the message's own words ("kal subah bhej dena").
  null if there is nothing.
"""


@lru_cache(maxsize=1)
def system_prompt() -> str:
    """The rules, then every example from parser_examples.json with its exact answer."""
    data = json.loads((HERE / "parser_examples.json").read_text(encoding="utf-8"))
    shots = [f"Message: {e['message']}\nAnswer: {json.dumps(e['expected'], ensure_ascii=False)}"
             for e in data["examples"]]
    return RULES + "\nExamples:\n\n" + "\n\n".join(shots)


def _inline_refs(node, defs):
    """Gemini reads a plain schema best: put each $ref's definition in place and drop titles."""
    if isinstance(node, dict):
        if "$ref" in node:
            return _inline_refs(defs[node["$ref"].split("/")[-1]], defs)
        return {k: _inline_refs(v, defs) for k, v in node.items() if k not in ("$defs", "title")}
    if isinstance(node, list):
        return [_inline_refs(v, defs) for v in node]
    return node


def _all_required(node):
    """Every key is asked for; a key that may be empty is null or [] instead of left out."""
    if isinstance(node, dict):
        if "properties" in node:
            node["required"] = list(node["properties"])
        for v in node.values():
            _all_required(v)
    elif isinstance(node, list):
        for v in node:
            _all_required(v)
    return node


@lru_cache(maxsize=1)
def response_schema() -> dict:
    schema = ParsedMessage.model_json_schema()
    return _all_required(_inline_refs(schema, schema.get("$defs", {})))


class ParserError(RuntimeError):
    """Gemini could not give a valid answer after TRIES attempts."""


@lru_cache(maxsize=1)
def _default_client():
    from google import genai  # imported here so the rest of the file works without the SDK

    if not os.environ.get("GEMINI_API_KEY"):
        raise ParserError("GEMINI_API_KEY is not set")
    return genai.Client()


def _ask_gemini(client, message: str, model: str) -> str:
    interaction = client.interactions.create(
        model=model,
        system_instruction=system_prompt(),
        input=message,
        response_format={"type": "text", "mime_type": "application/json", "schema": response_schema()},
        generation_config={"temperature": 0},
        store=False,  # orders hold customer names: do not keep them on Google's side
    )
    return interaction.output_text or ""


def parse_message(message: str, client=None, model: str | None = None) -> ParsedMessage:
    """One message -> ParsedMessage. Raises ParserError if no valid answer comes back."""
    message = (message or "").strip()
    if not message:
        return ParsedMessage(intent=Intent.UNKNOWN)
    client = client or _default_client()
    model = model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)

    last_error = ""
    wait = WAIT_SECONDS
    for attempt in range(TRIES):
        try:
            return clean(ParsedMessage.model_validate_json(_ask_gemini(client, message, model)))
        except ValidationError as e:
            last_error = f"answer does not fit the schema: {e.errors()[:3]}"
        except ParserError:
            raise
        except Exception as e:  # network error, rate limit, server busy
            last_error = f"{type(e).__name__}: {e}"
            if attempt < TRIES - 1:
                time.sleep(wait)
                wait *= 2
    raise ParserError(last_error)


def clean(parsed: ParsedMessage) -> ParsedMessage:
    """Small fixes the model sometimes misses: blank strings become null, items only where they belong."""
    if parsed.customer_name is not None and not parsed.customer_name.strip():
        parsed.customer_name = None
    if parsed.note is not None and not parsed.note.strip():
        parsed.note = None
    if parsed.intent in (Intent.KHATA_QUERY, Intent.MARK_DELIVERED, Intent.UNKNOWN):
        parsed.items = []
    for item in parsed.items:
        if item.brand is not None and not item.brand.strip():
            item.brand = None
        if item.model is not None and not item.model.strip():
            item.model = None
        item.item = item.item.strip().lower()
    return parsed
