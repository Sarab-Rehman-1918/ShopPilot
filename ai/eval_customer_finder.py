"""
ai/eval_customer_finder.py - runs the Customer finder on every test order that names a customer
(docs/test_data/test_orders.json) against the 30 test customers, and compares the result with
customer_match: a customer's name, "ask" or "new".

    py ai/eval_customer_finder.py

Uses the expected parser answer's customer_name, so it checks the finder alone. No API key needed.
"""

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from ai.customer_finder import Customer, find_customer  # noqa: E402

DATA = ROOT / "docs" / "test_data"


def load_test_customers() -> list[Customer]:
    with open(DATA / "test_customers.csv", encoding="utf-8", newline="") as f:
        return [Customer(id=n, name=r["name"], business_name=r["business_name"] or None, area=r["area"] or None)
                for n, r in enumerate(csv.DictReader(f), start=1)]


def answer(result, customers) -> str:
    """The finder's result written the way test_orders.json writes customer_match."""
    if result.status == "found":
        return next(c.name for c in customers if c.id == result.customer_id)
    return result.status


def run() -> list[dict]:
    customers = load_test_customers()
    orders = json.loads((DATA / "test_orders.json").read_text(encoding="utf-8"))["orders"]
    rows = []
    for o in orders:
        typed = o["expected"]["customer_name"]
        if typed is None:
            continue
        got = answer(find_customer(typed, customers), customers)
        rows.append({"id": o["id"], "typed": typed, "want": o["customer_match"], "got": got})
    return rows


def main():
    rows = run()
    wrong = [r for r in rows if r["got"] != r["want"]]
    for r in wrong:
        print(f"WRONG {r['id']}: '{r['typed']}' -> {r['got']}, should be {r['want']}")
    right = len(rows) - len(wrong)
    print(f"{right}/{len(rows)} customer names right ({right / len(rows):.1%})")
    raise SystemExit(1 if wrong else 0)


if __name__ == "__main__":
    main()
