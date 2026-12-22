"""
ai/product_matcher.py - matches each item the parser read to one product of the shop's catalogue.

    from ai.product_matcher import Product, match_item
    products = [Product.from_row(r) for r in rows]   # rows from GET /products/{id} or the catalogue CSV
    result = match_item(parsed.items[0], products)
    result.matched        # MatchedItem: product_id, match_confidence (0-1), needs_review
    result.status         # "found", "several" (ask the shopkeeper) or "not_found" (flag as unknown)
    result.choices        # the products that fit, best first: show these when status is "several"

A product fits when it has the brand, the model code, the kind of thing and every detail the item gives.
Model codes are compared without spaces, dashes and case ("dw 295" = "DW-295") and must be the whole
code, so "55P7L" is not "55P79L". Words are compared with RapidFuzz so small spelling mistakes still fit.
Anything that is not exactly one product is flagged for the shopkeeper.
"""

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

try:
    from ai.parser_schema import MatchedItem, OrderItem
except ModuleNotFoundError:  # run from inside the ai folder
    from parser_schema import MatchedItem, OrderItem

WORD_FIT = 85        # rapidfuzz ratio (0-100) at which a word counts as the same word
MAX_CHOICES = 5      # most products to show when asking
MODEL_RUN = 3        # a model code may be written as up to 3 words ("DW 560 INV")

# Words in a product's text that mean the same as a word the parser writes.
SAME_WORD = {"inv": "inverter", "fridge": "refrigerator"}
# Kinds the parser writes that a catalogue may name differently.
KIND_NAMES = {"ac": ["ac", "air conditioner"], "geyser": ["geyser", "water heater"],
              "refrigerator": ["refrigerator", "fridge"], "fan": ["fan", "pankha"],
              "iron": ["iron"]}


def words(text: str | None) -> list[str]:
    """Lowercase words; dashes and slashes split words, a decimal point stays ("1.5")."""
    found = re.findall(r"[a-z0-9]+(?:\.[0-9]+)?", (text or "").lower())
    return [SAME_WORD.get(w, w) for w in found]


def squash(text: str | None) -> str:
    """Letters and digits only: 'DW-295' -> 'dw295', 'GW-JL500FS' -> 'gwjl500fs'."""
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


@dataclass
class Product:
    id: int
    display_name: str
    brand: str | None = None
    model: str = ""
    variant: str = ""
    category: str = ""
    aliases: list[str] = field(default_factory=list)

    @classmethod
    def from_row(cls, row: dict, id: int | None = None) -> "Product":
        """A product from the API (brand and category as {id, name}) or a catalogue CSV row (plain text)."""
        def name(v):
            return v.get("name") if isinstance(v, dict) else v

        aliases = row.get("aliases") or []
        if isinstance(aliases, str):
            aliases = [a for a in aliases.split("|") if a.strip()]
        return cls(id=row["id"] if id is None else id, display_name=row["display_name"],
                   brand=name(row.get("brand")) or row.get("brand_name"), model=row.get("model") or "",
                   variant=row.get("variant") or "", category=name(row.get("category")) or row.get("category_name") or "",
                   aliases=list(aliases))

    def text_words(self) -> list[str]:
        return words(" ".join([self.display_name, self.variant, self.category, *self.aliases]))

    def code_runs(self) -> set[str]:
        """Every run of 1 to MODEL_RUN neighbouring words of the name and model, squashed."""
        runs = set()
        for text in (self.display_name, self.model):
            parts = [squash(re.sub(r"\.0+$", "", p)) for p in re.split(r"[\s/()]+", text)]  # "9101.0" -> "9101"
            parts = [p for p in parts if p]
            for n in range(1, MODEL_RUN + 1):
                runs.update("".join(parts[i:i + n]) for i in range(len(parts) - n + 1))
        return runs


@dataclass
class MatchResult:
    matched: MatchedItem
    status: str                                    # found, several or not_found
    choices: list[Product] = field(default_factory=list)


def _has_words(wanted: list[str], have: list[str]) -> bool:
    """Every wanted word is in have, one after the other is not needed; spelling may be a little off."""
    return all(w in have or max((fuzz.ratio(w, h) for h in have), default=0) >= WORD_FIT for w in wanted)


def _brand_fits(item: OrderItem, p: Product) -> bool:
    return item.brand is None or (p.brand is not None and fuzz.ratio(item.brand.lower(), p.brand.lower()) >= WORD_FIT)


def _model_fits(item: OrderItem, p: Product) -> bool:
    return item.model is None or squash(item.model) in p.code_runs()


def _kind_fits(item: OrderItem, have: list[str]) -> bool:
    names = KIND_NAMES.get(item.item, [item.item])
    return any(_has_words(words(n), have) for n in names)


def _details_fit(item: OrderItem, have: list[str]) -> bool:
    return all(_has_words(words(d), have) for d in item.details)


def candidates(item: OrderItem, products: list[Product]) -> tuple[list[Product], bool]:
    """Products with the item's brand, model and kind. If some also have every detail, only those, and
    the second value is True; if none do, all of them, and False (a detail did not fit)."""
    fits = []
    for p in products:
        have = p.text_words()
        if _brand_fits(item, p) and _model_fits(item, p) and (item.model is not None or _kind_fits(item, have)):
            fits.append((p, have))
    with_details = [p for p, have in fits if _details_fit(item, have)]
    if with_details:
        return with_details, True
    return [p for p, _ in fits], not item.details


def match_item(item: OrderItem, products: list[Product]) -> MatchResult:
    fits, details_ok = candidates(item, products)
    if len(fits) == 1:
        p = fits[0]
        if not details_ok:                 # the only product of that model/kind, but a detail differs
            confidence, review = 0.6, True
        else:
            confidence, review = (1.0 if item.model is not None else 0.9), False
        return MatchResult(MatchedItem(item=item, product_id=p.id, match_confidence=confidence, needs_review=review),
                           "found", fits)
    if fits:
        return MatchResult(MatchedItem(item=item, product_id=None, match_confidence=round(1 / len(fits), 2),
                                       needs_review=True), "several", fits[:MAX_CHOICES])
    return MatchResult(MatchedItem(item=item, product_id=None, match_confidence=0.0, needs_review=True), "not_found")


def match_items(items: list[OrderItem], products: list[Product]) -> list[MatchResult]:
    return [match_item(i, products) for i in items]
