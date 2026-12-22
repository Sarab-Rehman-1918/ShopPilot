"""
ai/parser_schema.py - the exact answer the AI parser must give for one WhatsApp message.
Read PARSER_RULES.md for the rules in plain words.

WHO USES THIS
- Parser:  Gemini structured output must return a ParsedMessage. Product matcher and Customer
           finder read it.
- Backend: orders.parsed stores ParsedMessage as JSON. Draft bill turns its items into bill lines.
- Bot:     decides what to do from `intent`.

WHAT THE PARSER DOES NOT DO
- It does not look up products, prices, stock or customers. It only writes down what the message says.
  product_id and match_confidence come later from the Product matcher (see MatchedItem below).

HOW TO USE IN CODE
    from parser_schema import ParsedMessage
    parsed = ParsedMessage.model_validate_json(gemini_answer_text)

Run  py check_parser_examples.py  after any change to this file.
"""

import re
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"


class Intent(str, Enum):
    """What the shopkeeper wants."""

    ORDER = "order"                    # a customer's order -> draft bill
    KHATA_QUERY = "khata_query"        # "Kamran ka khata"         -> customer's balance
    STOCK_QUERY = "stock_query"        # "Gree 1.5 ton AC ka stock" -> stock of an item
    MARK_DELIVERED = "mark_delivered"  # "Kamran ka order deliver" -> mark the order delivered
    UNKNOWN = "unknown"                # greeting, question, anything else


class Unit(str, Enum):
    """Same list as products.unit and bill_items.unit in the database."""

    PIECE = "piece"
    SET = "set"
    PAIR = "pair"
    BOX = "box"
    DOZEN = "dozen"
    METRE = "metre"
    JOB = "job"


class Payment(str, Enum):
    """How the customer will pay, only if the message says it."""

    CREDIT = "credit"  # udhaar, khate mein, baad mein dega, on credit
    CASH = "cash"      # cash, naqd, abhi dega


class OrderItem(BaseModel):
    """One thing the customer asked for, written down as the message says it."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(
        min_length=1,
        description="The exact words of this item from the message, quantity included. "
        "Example: '3 set Dawlance dedh ton AC'.",
    )
    item: str = Field(
        min_length=1,
        description="What kind of thing it is, short, in lowercase English. "
        "Examples: 'ac', 'led tv', 'refrigerator', 'washing machine', 'geyser'. "
        "Common words become the standard name: 'fridge' -> 'refrigerator', 'LED' -> 'led tv', "
        "'microwave' -> 'microwave oven', 'pankha' -> 'fan', 'istri' -> 'iron'. "
        "If the kind is not said, use the main word as written ('automatic').",
    )
    brand: Optional[str] = Field(
        default=None,
        description="Brand in English letters, spelling fixed if obvious ('dawlence' -> 'Dawlance', "
        "'ڈاؤلینس' -> 'Dawlance'). Null if not said.",
    )
    model: Optional[str] = Field(
        default=None,
        description="Model code as written ('GS-18PITH11W', '55P7L', '9178'). Null if not said.",
    )
    details: list[str] = Field(
        default_factory=list,
        description="Other words that pick the exact product: tonnage, screen size, capacity, series, colour, "
        "type. In English letters, normalised: 'dedh ton' -> '1.5 ton', '55\"'/'55 انچ' -> '55 inch', "
        "'inv' -> 'inverter'. See detail_is_normalised().",
    )
    quantity: int = Field(
        default=1,
        ge=1,
        description="How many, as a whole number. Words become numbers: 'ek' -> 1, 'do' -> 2. "
        "1 if the message gives no number.",
    )
    unit: Optional[Unit] = Field(
        default=None,
        description="The unit only if the message says it: 'set' -> set, 'adad' -> piece, 'darjan' -> dozen, "
        "'dabba' -> box, 'jora' -> pair, 'meter/gaz' -> metre. Null otherwise; the product's own unit is used.",
    )


class ParsedMessage(BaseModel):
    """The parser's whole answer for one message (text or voice transcript)."""

    model_config = ConfigDict(extra="forbid")

    intent: Intent
    customer_name: Optional[str] = Field(
        default=None,
        description="The customer's name as typed, with words like bhai/baji/sahib/ke liye removed. "
        "'Kamran bhai' -> 'Kamran', 'Sana baji ke liye' -> 'Sana'. Keep place words that tell people apart: "
        "'bilal hall road' -> 'Bilal Hall Road'. Always in English letters, first letters capital "
        "('عمران' -> 'Imran'). Null if no name.",
    )
    payment: Optional[Payment] = Field(
        default=None,
        description="Only if the message says how the customer pays. Null otherwise.",
    )
    items: list[OrderItem] = Field(
        default_factory=list,
        description="For order: every item asked for. For stock_query: the item asked about "
        "(quantity 1). For khata_query, mark_delivered and unknown: empty.",
    )
    note: Optional[str] = Field(
        default=None,
        description="Anything useful that does not fit above, short: 'kal subah bhej dena'. Null if none.",
    )


class MatchedItem(BaseModel):
    """
    NOT made by the parser. The Product matcher (Week 3) adds this to each OrderItem.
    Draft bill reads it: product_id -> bill_items.product_id, confidence -> bill_items.match_confidence.
    """

    model_config = ConfigDict(extra="forbid")

    item: OrderItem
    product_id: Optional[int] = Field(default=None, description="Null if no product matched.")
    match_confidence: float = Field(ge=0, le=1)
    needs_review: bool = Field(description="True if unsure or not matched; shopkeeper must pick.")


# Number words and spellings that must already be turned into the standard form inside details.
_NOT_NORMALISED = re.compile(r"\b(ek|do|dedh|dhai|teen|inches|inv|invertor|kilo|kgs)\b|\"|meter|metre", re.IGNORECASE)


def detail_is_normalised(detail: str) -> bool:
    """True if one details entry follows the rules: English letters, '1.5 ton', '55 inch', '10 kg', 'inverter'."""
    if not detail.isascii() or detail != detail.strip() or _NOT_NORMALISED.search(detail):
        return False
    if re.search(r"(\d|\b)ton\b", detail, re.IGNORECASE) and not re.fullmatch(r"\d+(\.\d+)? ton", detail):
        return False
    if re.search(r"inch", detail, re.IGNORECASE) and not re.fullmatch(r"\d+ inch", detail):
        return False
    return True


def gemini_schema() -> dict:
    """JSON schema to pass to Gemini as the response schema (structured output)."""
    return ParsedMessage.model_json_schema()
