"""
ai/eval_product_matcher.py - runs the Product matcher on every item of the 100 test orders
(docs/test_data/test_orders.json) against the demo appliance catalogue, and compares the result with
item_matches: a product's display_name, or null with why "several fit" / "not in catalogue".

    py ai/eval_product_matcher.py

Uses the expected parser answer's items, so it checks the matcher alone. No API key needed.
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from ai.parser_schema import OrderItem  # noqa: E402
from ai.product_matcher import Product, match_item  # noqa: E402

CATALOGUE = ROOT / "backend" / "db" / "demo" / "demo_catalogue_appliances.csv"
ORDERS = ROOT / "docs" / "test_data" / "test_orders.json"
WHY = {"several": "several fit", "not_found": "not in catalogue"}


def load_catalogue() -> list[Product]:
    with open(CATALOGUE, encoding="utf-8", newline="") as f:
        return [Product.from_row(r, id=n) for n, r in enumerate(csv.DictReader(f), start=1)]


def answer(result, products) -> dict:
    """The matcher's result written the way test_orders.json writes item_matches."""
    if result.status in ("found", "close"):
        return {"match": next(p.display_name for p in products if p.id == result.matched.product_id)}
    return {"match": None, "why": WHY[result.status]}


def run() -> list[dict]:
    products = load_catalogue()
    rows = []
    for o in json.loads(ORDERS.read_text(encoding="utf-8"))["orders"]:
        for item, want in zip(o["expected"]["items"], o["item_matches"]):
            got = answer(match_item(OrderItem.model_validate(item), products), products)
            rows.append({"id": o["id"], "text": item["text"], "want": want, "got": got})
    return rows


def main():
    rows = run()
    wrong = [r for r in rows if r["got"] != r["want"]]
    for r in wrong:
        print(f"WRONG {r['id']}: '{r['text']}' -> {r['got']}, should be {r['want']}")
    right = len(rows) - len(wrong)
    print(f"{right}/{len(rows)} items right ({right / len(rows):.1%})")
    raise SystemExit(1 if wrong else 0)


if __name__ == "__main__":
    main()
