"""Full test, AI part (WBS Week 4, Hannan): Abbas's 100 test orders through the whole reading chain.

For each message it does what the bot will do before a bill is made:
  1. the Parser reads the message (Gemini; or, without a key, the right answer from the test set);
  2. the Customer finder picks the customer from the 30 test customers (or says ask / new);
  3. the Product matcher picks each item from the demo appliance catalogue (or says several / not found).

Then it fills the columns of the test plan's Order checks tab, for every order:
  Read right      the Parser's answer is fully right (Abbas's own comparison, ai/eval_parser.py)
  Customer right  the finder's answer is the right customer, or rightly asks / says new
  Items right     every item is the right product, or rightly asks the shopkeeper
  Bill right      all three: the bot would make the right bill, or rightly ask first

Voice orders: once Abbas's Voice to text has turned the members' voice notes into text, give the
transcripts with --transcripts (a JSON file {"T001": "the text", ...}); those orders are then read from
the transcript instead of the written message, so the voice orders are tested from the voice note on.

    py fulltest/ai_chain.py                                  right Parser answers (no key needed)
    py fulltest/ai_chain.py --parser gemini                  the real Parser (needs GEMINI_API_KEY)
    py fulltest/ai_chain.py --parser gemini --transcripts voice.json --delay 4

Writes fulltest/results/ai_chain_<time>.csv (not committed). Only demo data.
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai.customer_finder import find_customer  # noqa: E402
from ai.eval_customer_finder import answer as customer_answer, load_test_customers  # noqa: E402
from ai.eval_parser import compare  # noqa: E402
from ai.eval_product_matcher import answer as item_answer, load_catalogue  # noqa: E402
from ai.parser_schema import OrderItem  # noqa: E402
from ai.product_matcher import match_item  # noqa: E402

ORDERS = ROOT / "docs" / "test_data" / "test_orders.json"
HERE = Path(__file__).resolve().parent
FIELDS = ["ID", "Language", "Voice", "Read from", "Message", "Read right", "Customer right", "Items right",
          "Bill right", "Customer: got", "Customer: should be", "Items: got", "Items: should be", "Notes"]


def expected_parser(order):
    return order["expected"]


def gemini_parser(order, text):
    from ai.parser import ParserError, parse_message
    try:
        return parse_message(text).model_dump(mode="json")
    except ParserError as e:
        return {"intent": "error", "customer_name": None, "payment": None, "items": [], "note": str(e)}


def yes(b):
    return "Yes" if b else "No"


def check_order(order, got, customers, products, read_from):
    """One row of the Order checks tab."""
    read = compare(got, order["expected"])
    row = {"ID": order["id"], "Language": order["language"], "Voice": "Yes" if order.get("voice") else "",
           "Read from": read_from, "Message": order["message"], "Read right": yes(read["all_right"])}
    notes = [k for k in ("intent", "customer_name", "payment", "item_count") if not read[k]]
    if order["expected"]["intent"] != "order":
        # Not an order (khata, stock, delivered, or nothing): only the reading counts.
        row.update({"Customer right": "", "Items right": "", "Bill right": "",
                    "Notes": "not an order" + ("; wrong: " + ", ".join(notes) if notes else "")})
        return row

    want_c = order["customer_match"]
    got_c = customer_answer(find_customer(got.get("customer_name"), customers), customers)
    if want_c is None:
        want_c = "no_name"                 # no name in the message: the bot must ask for one
    customer_ok = got_c == want_c

    want_items = [m["match"] or m.get("why") for m in order["item_matches"]]
    got_items = []
    for it in got.get("items") or []:
        try:
            item = OrderItem.model_validate(it)
        except ValueError:
            got_items.append("unreadable item")
            continue
        a = item_answer(match_item(item, products), products)
        got_items.append(a["match"] or a["why"])
    items_ok = got_items == want_items
    quantities_ok = [i.get("quantity") for i in got.get("items") or []] == \
                    [i.get("quantity") for i in order["expected"]["items"]]
    payment_ok = got.get("payment") == order["expected"]["payment"]

    if not quantities_ok:
        notes.append("quantity")
    row.update({
        "Customer right": yes(customer_ok), "Items right": yes(items_ok),
        "Bill right": yes(customer_ok and items_ok and quantities_ok and payment_ok),
        "Customer: got": got_c, "Customer: should be": want_c,
        "Items: got": " | ".join(got_items), "Items: should be": " | ".join(want_items),
        "Notes": ("wrong: " + ", ".join(notes)) if notes else "",
    })
    return row


def run(orders, parser="expected", transcripts=None, delay=0.0, log=print):
    customers = load_test_customers()
    products = load_catalogue()
    transcripts = transcripts or {}
    rows = []
    for n, o in enumerate(orders, start=1):
        text = transcripts.get(o["id"], o["message"])
        read_from = "voice transcript" if o["id"] in transcripts else "written message"
        got = expected_parser(o) if parser == "expected" else gemini_parser(o, text)
        row = check_order(o, got, customers, products, read_from)
        rows.append(row)
        log(f"{o['id']} {row['Voice'] and 'voice' or 'text ':5} read {row['Read right']:3} "
            f"customer {row['Customer right'] or '-':3} items {row['Items right'] or '-':3} "
            f"bill {row['Bill right'] or '-':3} {row['Notes']}")
        if parser != "expected" and delay and n < len(orders):
            time.sleep(delay)
    return rows


def summary(rows):
    out = {}
    for group, keep in (("all", lambda r: True), ("text", lambda r: not r["Voice"]), ("voice", lambda r: r["Voice"])):
        rs = [r for r in rows if keep(r)]
        orders = [r for r in rs if r["Bill right"] != ""]
        out[group] = {
            "messages": len(rs),
            "read right": sum(r["Read right"] == "Yes" for r in rs),
            "orders": len(orders),
            "customer right": sum(r["Customer right"] == "Yes" for r in orders),
            "items right": sum(r["Items right"] == "Yes" for r in orders),
            "bill right": sum(r["Bill right"] == "Yes" for r in orders),
        }
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Abbas's 100 test orders through Parser, Customer finder and Product matcher.")
    ap.add_argument("--parser", choices=["expected", "gemini"], default="expected",
                    help="expected = the right answers (checks the finder and matcher); gemini = the real Parser")
    ap.add_argument("--transcripts", help='JSON file {"T001": "voice note as text", ...} from Voice to text')
    ap.add_argument("--ids", nargs="*", help="only these order ids")
    ap.add_argument("--delay", type=float, default=0, help="seconds between Gemini calls (rate limits)")
    ap.add_argument("--out", help="results CSV (default fulltest/results/ai_chain_<time>.csv)")
    args = ap.parse_args(argv)
    if args.parser == "gemini":
        from ai.eval_parser import load_env_file
        load_env_file()
    orders = json.loads(ORDERS.read_text(encoding="utf-8"))["orders"]
    if args.ids:
        orders = [o for o in orders if o["id"] in set(args.ids)]
    transcripts = json.loads(Path(args.transcripts).read_text(encoding="utf-8")) if args.transcripts else None
    rows = run(orders, args.parser, transcripts, args.delay)
    out = Path(args.out) if args.out else HERE / "results" / f"ai_chain_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print()
    for group, s in summary(rows).items():
        if s["messages"]:
            print(f"{group:5}: read right {s['read right']}/{s['messages']}, of {s['orders']} orders: "
                  f"customer right {s['customer right']}, items right {s['items right']}, bill right {s['bill right']}")
    print(f"Results: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
