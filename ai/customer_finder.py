"""
ai/customer_finder.py - matches the customer name the shopkeeper typed (the parser's customer_name)
to one of the shop's saved customers.

    from ai.customer_finder import find_customer
    result = find_customer("Kamran Raza", customers)   # customers: rows from GET /customers
    result.status        # "found", "ask" (two or more fit) or "new" (none fit); "no_name" if nothing typed
    result.customer_id   # set only when status is "found"
    result.choices       # the customers that fit, best first: show these when status is "ask"

Every typed word must fit a word of the customer's name, business name or area, so "Bilal Hall Road"
finds the Bilal whose shop is on Hall Road. Small spelling mistakes still fit ("Kamraan", "Mehmood").
If any customer fits every word exactly, only exact fits count, so a spelling neighbour is not asked about.
"""

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

WORD_FIT = 85        # rapidfuzz ratio (0-100) at which a typed word counts as the same word
MAX_CHOICES = 5      # most customers to show when asking

# Words people add around a name that are not part of it.
FILLER = {"bhai", "bhaijan", "baji", "sahib", "saab", "sb", "ji", "janab", "mr", "mrs", "ms", "miss",
          "ke", "liye", "ko", "ka", "ki", "for", "to", "the"}


@dataclass
class Customer:
    """One saved customer, with the fields the finder uses (same names as GET /customers)."""

    id: int
    name: str
    business_name: str | None = None
    area: str | None = None

    @classmethod
    def from_row(cls, row: dict) -> "Customer":
        return cls(id=row["id"], name=row["name"], business_name=row.get("business_name"), area=row.get("area"))

    def words(self) -> list[str]:
        return words(" ".join(x for x in (self.name, self.business_name, self.area) if x))

    def label(self) -> str:
        extra = ", ".join(x for x in (self.business_name, self.area) if x)
        return f"{self.name} ({extra})" if extra else self.name


@dataclass
class CustomerMatch:
    status: str                                   # found, ask, new or no_name
    customer_id: int | None = None
    choices: list[Customer] = field(default_factory=list)


def words(text: str | None) -> list[str]:
    """Lowercase words in English letters and digits, with filler words like bhai and ke liye removed."""
    return [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in FILLER]


def _fit(typed: list[str], have: list[str], exact: bool) -> float | None:
    """Average closeness if every typed word fits one of the customer's words, else None."""
    total = 0.0
    for t in typed:
        if exact:
            best = 100.0 if t in have else 0.0
        else:
            best = max((fuzz.ratio(t, h) for h in have), default=0.0)
        if best < (100 if exact else WORD_FIT):
            return None
        total += best
    return total / len(typed)


def find_customer(typed: str | None, customers: list[Customer | dict]) -> CustomerMatch:
    typed_words = words(typed)
    if not typed_words:
        return CustomerMatch("no_name")
    people = [c if isinstance(c, Customer) else Customer.from_row(c) for c in customers]

    fits = [(100.0, c) for c in people if _fit(typed_words, c.words(), exact=True) is not None]
    if not fits:
        fits = [(s, c) for c in people if (s := _fit(typed_words, c.words(), exact=False)) is not None]
    fits.sort(key=lambda t: (-t[0], len(t[1].words())))   # closest first; then the shorter, plainer record

    if not fits:
        return CustomerMatch("new")
    if len(fits) == 1:
        return CustomerMatch("found", fits[0][1].id, [fits[0][1]])
    return CustomerMatch("ask", None, [c for _, c in fits[:MAX_CHOICES]])
