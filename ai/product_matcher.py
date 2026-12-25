"""
ai/product_matcher.py - matches each item the parser read to one product of the shop's catalogue.

    from ai.product_matcher import Product, match_item
    products = [Product.from_row(r) for r in rows]   # rows from GET /products/{id} or the catalogue CSV
    result = match_item(parsed.items[0], products)
    result.matched        # MatchedItem: product_id, match_confidence (0-1), needs_review
    result.status         # "found", "close", "several" (ask the shopkeeper) or "not_found" (ask too)
    result.choices        # the products that fit, best first: show these when asking

A product fits when it has the brand, the model code, the kind of thing and every detail the item gives.
Model codes are compared without spaces, dashes and case ("dw 295" = "DW-295") and must be the whole
code, so "55P7L" is not "55P79L". Words are compared with RapidFuzz so small spelling mistakes still fit.

If nothing fits exactly but only one product comes close, that product is used with status "close" and
match_confidence 0.8, so the bill can mark it. Close means:
- a model code with the same digits and nearly the same letters ("DW 230 QP" -> "DW 230 QB"), or a code
  cut short ("GA-170" -> "GA-170W1"). Different digits are a different model and are never close.
- a series name that is a little off ("Prime PureSense" -> "Prima PurSense").
Everything else is flagged for the shopkeeper.
"""

import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz
from rapidfuzz.distance import Indel

try:
    from ai.parser_schema import MatchedItem, OrderItem
except ModuleNotFoundError:  # run from inside the ai folder
    from parser_schema import MatchedItem, OrderItem

WORD_FIT = 85        # rapidfuzz ratio (0-100) at which a word counts as the same word
MAX_CHOICES = 5      # most products to show when asking
CODE_SIMILAR = 75    # ratio at which a code is worth showing to the shopkeeper
CODE_CLOSE = 85      # ratio at which a code with the same digits is close
CODE_EDITS = 2       # and at most this many letters added or removed (one letter swapped = 2)
SERIES_CLOSE = 75    # ratio at which a series name is close
CLOSE_CONFIDENCE = 0.8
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
        return runs | {squash(self.model)} - {""}      # a whole long code ("9191 WB Avante GD") fits too


@dataclass
class MatchResult:
    matched: MatchedItem
    status: str                                    # found, close, several or not_found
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


def _digits(code: str) -> str:
    return re.sub(r"[^0-9]", "", code)


def _close_codes(item: OrderItem, products: list[Product]) -> list[Product]:
    """Products whose code is the item's code cut short; if none, those with the same digits and close letters."""
    code = squash(item.model)
    if not _digits(code):
        return []
    cut_short = [p for p in products
                 if any(r.startswith(code) and not r[len(code):len(code) + 1].isdigit() for r in p.code_runs())]
    if cut_short:
        return cut_short
    return [p for p in products
            if any(_digits(r) == _digits(code) and fuzz.ratio(code, r) >= CODE_CLOSE
                   and Indel.distance(code, r) <= CODE_EDITS for r in p.code_runs())]


def _similar_codes(item: OrderItem, products: list[Product]) -> list[Product]:
    """Products with a code that only looks like the item's: never chosen, only shown to the shopkeeper."""
    code = squash(item.model)
    scored = [(max((fuzz.ratio(code, r) for r in p.code_runs()), default=0), p) for p in products]
    return [p for score, p in sorted(scored, key=lambda t: -t[0]) if score >= CODE_SIMILAR]


def _close_series(item: OrderItem, products: list[Product]) -> list[Product]:
    """Products where the details that do not fit exactly are, read together, close to words of the name."""
    close = []
    for p in products:
        have = p.text_words()
        missing = squash(" ".join(d for d in item.details if not _has_words(words(d), have)))
        parts = [squash(w) for w in words(p.display_name)]
        runs = {"".join(parts[a:a + n]) for n in range(1, MODEL_RUN + 1) for a in range(len(parts) - n + 1)}
        if len(missing) >= 5 and max((fuzz.ratio(missing, r) for r in runs), default=0) >= SERIES_CLOSE:
            close.append(p)
    return close


def _result(item: OrderItem, status: str, choices: list[Product], product: Product | None = None,
            confidence: float = 0.0, review: bool = True) -> MatchResult:
    matched = MatchedItem(item=item, product_id=product.id if product else None,
                          match_confidence=confidence, needs_review=review)
    return MatchResult(matched, status, choices[:MAX_CHOICES])


def _ask(item: OrderItem, fits: list[Product]) -> MatchResult:
    return _result(item, "several", fits, confidence=round(1 / len(fits), 2))


def match_item(item: OrderItem, products: list[Product]) -> MatchResult:
    wanted = item
    if item.model is not None and not _digits(item.model):
        # A "model" without digits is a series name ("Prime PureSense"): look for it like a detail.
        if not any(_brand_fits(item, p) and _model_fits(item, p) for p in products):
            wanted = item.model_copy(update={"model": None, "details": [*item.details, item.model]})

    same_kind = [p for p in products if _brand_fits(wanted, p) and _kind_fits(wanted, p.text_words())]
    if wanted.model is None:
        fits, exact = same_kind, True
    else:
        fits, exact = [p for p in products if _brand_fits(wanted, p) and _model_fits(wanted, p)], True
        if not fits:
            fits, exact = _close_codes(wanted, same_kind), False
    if not fits:
        return _result(item, "not_found", _similar_codes(wanted, same_kind) if wanted.model else [])

    with_details = [p for p in fits if _details_fit(wanted, p.text_words())]
    if len(with_details) > 1 and wanted.model is not None and wanted.details:
        # "9191 WB" + "Avante GD" is one product's whole code, although "Avante+ GD INV" has these words too.
        whole = squash(" ".join([wanted.model, *wanted.details]))
        same_code = [p for p in with_details if squash(p.model) == whole]
        with_details = same_code if len(same_code) == 1 else with_details
    if with_details:
        if len(with_details) > 1:
            return _ask(item, with_details)
        p = with_details[0]
        if not exact:
            return _result(item, "close", [p], p, CLOSE_CONFIDENCE, review=False)
        return _result(item, "found", [p], p, 1.0 if wanted.model is not None else 0.9, review=False)

    # A detail does not fit any product. Sizes and tonnage (details with a digit) must still be right.
    sizes = [d for d in wanted.details if _digits(d)]
    right_size = [p for p in fits if all(_has_words(words(d), p.text_words()) for d in sizes)]
    close = _close_series(wanted, right_size)
    if len(close) == 1:
        return _result(item, "close", close, close[0], CLOSE_CONFIDENCE, review=False)
    fits = close or right_size or fits
    if len(fits) == 1:             # the only product of that model or kind, but a detail differs
        return _result(item, "found" if exact else "several", fits, fits[0] if exact else None, 0.6)
    return _ask(item, fits)


def match_items(items: list[OrderItem], products: list[Product]) -> list[MatchResult]:
    return [match_item(i, products) for i in items]
