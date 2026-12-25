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
import re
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
  tells people apart stays ("bilal hall road" -> "Bilal Hall Road", "Mirza Batteries"), also when it is joined
  with from, se, wale or a comma ("Nasir from Saddar" -> "Nasir Saddar"). Always English
  letters with capital first letters ("عمران" -> "Imran"). null if there is no name.
payment: "credit" (udhaar, ادھار, khate mein, baad mein, on credit) or "cash" (cash, naqd, نقد).
  null if not said, or if it is mixed ("aadha cash"); a mixed payment goes in note.
items: for an order every item asked for; for a stock_query the one item asked about (quantity 1);
  for khata_query, mark_delivered and unknown an empty list. For each item:
  text: the exact words of this item from the message, quantity included, copied character for character.
  item: the kind of thing in short lowercase English: ac, led tv, refrigerator, deep freezer,
    washing machine, spinner, microwave oven, built-in oven, hob, hood, dishwasher, geyser,
    water dispenser, room heater, fan, air cooler, air fryer, electric kettle, iron, steam iron, hair dryer,
    juicer, toaster. fridge/فریج -> refrigerator, LED/ایل ای ڈی -> led tv,
    microwave -> microwave oven, gyser/گیزر -> geyser, dispenser -> water dispenser, heater -> room heater,
    pankha/پنکھا -> fan, cooler -> air cooler, kettle/کیتلی -> electric kettle, istri/استری -> iron.
    If the kind is not said, use the main word as written ("1 Dawlance DWT 9560 automatic" -> "automatic").
    If the kind is said, words like automatic go in details ("automatic washing machine" -> item
    "washing machine", details ["automatic"]).
  brand: in English letters, obvious spelling fixed: dawlence/ڈاؤلینس -> Dawlance, گری -> Gree,
    ٹی سی ایل -> TCL, super asiya/سپر ایشیا -> Super Asia, ایکو اسٹار -> EcoStar. null if not said.
    The kind of thing is never the brand: "ہیئر ڈرائر" is a hair dryer without a brand, not Haier.
  model: the model code as written ("GS-18PITH11W", "55P7L", "9178", "DW 560").
    Short capital letters written with the number belong to it ("9173 WB", "DF-400 ES", "DW 220 S"); the
    series words after them are details. A number right after a
    series name is the model ("Mega Flex 30" -> model "30", details ["Mega Flex"]). null if not said.
  details: other words that pick out the exact product, in English letters and standard form:
    ek ton -> "1 ton", dedh ton/ڈیڑھ ٹن -> "1.5 ton", do ton -> "2 ton", 55" / 55 inch / 55 انچ -> "55 inch",
    kilo -> "kg" and لیٹر -> "litre" with exactly the number that is said, inv/Inverter -> "inverter", series names ("Chrome Pro", "Mega Flex", "Plus"),
    types ("cabinet", "floor standing", "gas", "instant", "oil", "bedroom", "mini bar"), colours.
    Only from words in the message: never work a size or tonnage out of a model code
    ("TCL 55P7L" has no "55 inch"). Not the brand, model, kind, quantity or unit. [] if none.
  quantity: a whole number of 1 or more. Number words become numbers: ek/ایک 1, do/دو 2, teen/تین 3,
    char/چار 4, paanch/پانچ 5, chay 6, saat 7, aath 8, nau 9, das 10. 1 if there is no number.
    Part of a dozen is counted in pieces, with unit null: aadha/half darjan -> 6, dedh darjan -> 18,
    dhai/ڈھائی darjan -> 30. Whole dozens stay dozens: "2 darjan" -> quantity 2, unit "dozen".
    If the customer corrects a number, the last one counts.
  unit: only if the message says it: set/سیٹ -> "set", adad -> "piece", darjan/dozen -> "dozen",
    dabba -> "box", carton -> "box", jora -> "pair", meter/gaz -> "metre". null otherwise, also for roll and packet.
Write a missing value as JSON null, never as the word "null".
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
            return clean(ParsedMessage.model_validate_json(_ask_gemini(client, message, model)), message)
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


# "aadha darjan" cannot be a whole number of dozens, so it is counted in pieces.
DOZEN = r"\s*(?:a\s+)?(?:darjan|darzan|dozen|درجن)"
PART_DOZENS = [(re.compile(rf"(?<!\w)(?:{words}){DOZEN}", re.IGNORECASE), pieces) for words, pieces in (
    ("aadha|adha|aadhi|adhi|half|آدھا|آدھی", 6), ("dedh|derh|ڈیڑھ", 18), ("dhai|dhaai|ڈھائی", 30))]

# Sizes that are always said as a number. Tons are left out: "dedh ton" has no digits in the message.
SIZE_UNITS = {"kg": "kg|kgs|kilo|kilogram|کلو|کلوگرام", "inch": "inch|inches|in|\"|″|انچ",
              "litre": "litres?|liters?|ltr|l|لیٹر"}
SIZE = re.compile(r"(\d+(?:\.\d+)?) ?(kg|inch|litre|liter|l)", re.IGNORECASE)
SMALLEST_CHECKED = 11        # smaller numbers are often said in words ("das kilo")


def _said_size(detail: str, message: str) -> str | None:
    """A size detail with the number the message really says. None if the message has no such number."""
    m = SIZE.fullmatch(detail.strip())
    if not m or float(m[1]) < SMALLEST_CHECKED - 1:
        return detail
    digits = message.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٫", "0123456789."))
    if re.search(rf"(?<![\d.]){re.escape(m[1])}(?![\d.])", digits):
        return detail
    unit = m[2].lower() if m[2].lower() in SIZE_UNITS else "litre"
    said = set(re.findall(rf"(\d+(?:\.\d+)?)\s*-?\s*(?:{SIZE_UNITS[unit]})(?!\w)", digits, re.IGNORECASE))
    if len(said) == 1:
        return f"{said.pop()} {m[2]}"
    return detail if float(m[1]) < SMALLEST_CHECKED or not said else None


# "do ton Gree AC" is one AC of 2 tons, not two ACs.
NUMBER_WORDS = {2: "2|۲|do|two|دو", 3: "3|۳|teen|three|تین", 4: "4|۴|char|chaar|four|چار"}


def _tons_as_quantity(item) -> bool:
    """True if the quantity is only the number in front of "ton" and is not said anywhere else."""
    words = NUMBER_WORDS.get(item.quantity)
    if not words:
        return False
    rest, tons = re.subn(rf"(?<![\w.])(?:{words})\s*-?\s*(?:tons?|ٹن)(?!\w)", " ", item.text, flags=re.IGNORECASE)
    return tons > 0 and not re.search(rf"(?<![\w.-])(?:{words})(?![\w.-])", rest, re.IGNORECASE)


def _blank(value: str | None) -> bool:
    return value is not None and value.strip().lower() in ("", "null", "none")


def clean(parsed: ParsedMessage, message: str = "") -> ParsedMessage:
    """Small fixes the model sometimes misses: blank strings become null, items only where they belong,
    part dozens in pieces, and no size that the message does not say."""
    if _blank(parsed.customer_name):
        parsed.customer_name = None
    if _blank(parsed.note):
        parsed.note = None
    if parsed.intent in (Intent.KHATA_QUERY, Intent.MARK_DELIVERED, Intent.UNKNOWN):
        parsed.items = []
    for item in parsed.items:
        if _blank(item.brand):
            item.brand = None
        if _blank(item.model):
            item.model = None
        item.item = item.item.strip().lower()
        for words, pieces in PART_DOZENS:
            if words.search(item.text):
                item.quantity, item.unit = pieces, None
        if _tons_as_quantity(item):
            item.quantity = 1
        if message:
            sizes = [_said_size(d, message) for d in item.details]
            item.details = [d for d in sizes if d is not None]
    return parsed
