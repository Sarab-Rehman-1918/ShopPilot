"""
ai/eval_parser.py - runs the parser on the 100 test orders (docs/test_data/test_orders.json) and
compares each answer with the expected one.

    py ai/eval_parser.py                      all 100 orders
    py ai/eval_parser.py --ids T001 T051      only these orders
    py ai/eval_parser.py --limit 10 --delay 4  first 10, waiting 4 seconds between calls
    py ai/eval_parser.py --orders docs/test_data/held_out_orders.json    the orders kept aside

Needs GEMINI_API_KEY (from the environment or the repo's .env file). Prints a score table and writes every wrong answer to ai/parser_eval.json
(or the file given with --out) so it can be read and fixed. That file is not kept in git.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from ai.parser import ParserError, parse_message  # noqa: E402

ORDERS = ROOT / "docs" / "test_data" / "test_orders.json"
ITEM_FIELDS = ("item", "brand", "model", "details", "quantity", "unit")


def _same(field, got, want):
    """Case and spacing never count as a mistake; details are compared as a set."""
    if field == "details":
        return {d.casefold().strip() for d in got} == {d.casefold().strip() for d in want}
    if isinstance(want, str) and isinstance(got, str):
        return " ".join(got.casefold().split()) == " ".join(want.casefold().split())
    return got == want


def _fits(field, got, expected):
    """True for the expected value or for one of the other right answers listed under "accept"."""
    wanted = [expected[field], *expected.get("accept", {}).get(field, [])]
    return any(_same(field, got[field], w) for w in wanted)


def compare(got: dict, want: dict) -> dict:
    """Field-by-field result for one message. Items are compared in the order the message gives them."""
    result = {
        "intent": got["intent"] == want["intent"],
        "customer_name": _fits("customer_name", got, want),
        "payment": got["payment"] == want["payment"],
        "item_count": len(got["items"]) == len(want["items"]),
        "items": [],
    }
    for g, w in zip(got["items"], want["items"]):
        result["items"].append({f: _fits(f, g, w) for f in ITEM_FIELDS})
    for _ in range(len(want["items"]) - len(got["items"])):
        result["items"].append({f: False for f in ITEM_FIELDS})
    result["all_right"] = (result["intent"] and result["customer_name"] and result["payment"]
                           and result["item_count"] and all(all(i.values()) for i in result["items"]))
    return result


def score(results: list[dict]) -> dict:
    """Percentages over all compared messages and items."""
    n = len(results) or 1
    items = [i for r in results for i in r["items"]]
    m = len(items) or 1
    table = {
        "messages fully right": sum(r["all_right"] for r in results) / n,
        "intent": sum(r["intent"] for r in results) / n,
        "customer name": sum(r["customer_name"] for r in results) / n,
        "payment": sum(r["payment"] for r in results) / n,
        "item count": sum(r["item_count"] for r in results) / n,
        "items fully right": sum(all(i.values()) for i in items) / m,
    }
    for f in ITEM_FIELDS:
        table[f"item {f}"] = sum(i[f] for i in items) / m
    return table


def load_env_file(path: Path = ROOT / ".env"):
    """Put KEY=value lines from the repo's .env into the environment (values already set win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main():
    load_env_file()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", nargs="*", help="only these order ids")
    ap.add_argument("--limit", type=int, help="only the first N orders")
    ap.add_argument("--delay", type=float, default=0, help="seconds to wait between calls (rate limits)")
    ap.add_argument("--out", default=str(HERE / "parser_eval.json"), help="file for the wrong answers")
    ap.add_argument("--orders", type=Path, default=ORDERS, help="file with the orders and right answers")
    args = ap.parse_args()

    orders = json.loads(args.orders.read_text(encoding="utf-8"))["orders"]
    if args.ids:
        orders = [o for o in orders if o["id"] in set(args.ids)]
    if args.limit:
        orders = orders[: args.limit]

    results, wrong = [], []
    for n, o in enumerate(orders, start=1):
        try:
            got = parse_message(o["message"]).model_dump(mode="json")
        except ParserError as e:
            got = {"intent": "error", "customer_name": None, "payment": None, "items": [], "note": str(e)}
        r = compare(got, o["expected"])
        results.append(r)
        print(f"{n:3}/{len(orders)} {o['id']} {'ok' if r['all_right'] else 'WRONG'}", flush=True)
        if not r["all_right"]:
            wrong.append({"id": o["id"], "message": o["message"], "expected": o["expected"], "got": got, "check": r})
        if args.delay and n < len(orders):
            time.sleep(args.delay)

    print()
    for name, value in score(results).items():
        print(f"{name:22} {value:6.1%}")
    Path(args.out).write_text(json.dumps(wrong, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(wrong)} wrong answers written to {args.out}")


if __name__ == "__main__":
    main()
