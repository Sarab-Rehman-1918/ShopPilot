"""
ai/eval_voice_orders.py - runs recorded voice notes through the whole reading chain and counts how many
would become the right draft bill. Aim: 80%.

    py ai/eval_voice_orders.py ai/Voices

The folder holds the recordings and answers.json, the right order of each recording:
    {"note1.ogg": {"customer": "Kamran Raza", "payment": "credit",
                   "items": [{"quantity": 2, "match": "Gree GEH-800 B/G Electric Heaters Room Heater"},
                             {"quantity": 1, "ask": true}]}}
payment is cash, credit or null. "ask" means several products fit, so the shopkeeper must be asked.
"customer": null means the name is not checked. The recordings are not deleted and not committed.

A bill is right when the products, quantities and payment are right (a customer the shopkeeper would be
asked about is counted apart). Needs GEMINI_API_KEY, and GROQ_API_KEY for the backup.
"""

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from ai.customer_finder import find_customer  # noqa: E402
from ai.eval_parser import load_env_file  # noqa: E402
from ai.eval_product_matcher import load_catalogue  # noqa: E402
from ai.parser import ParserError, parse_message  # noqa: E402
from ai.product_matcher import match_item  # noqa: E402
from ai.voice_orders import read_voice  # noqa: E402
from ai.voice_to_text import MIME_BY_SUFFIX  # noqa: E402

AIM = 0.80


def check(parsed, want: dict, products) -> dict:
    """Compare one parsed voice note with its right answer."""
    names = {p.id: p.display_name for p in products}
    got = []
    for item in parsed.items:
        r = match_item(item, products)
        got.append({"quantity": item.quantity, "status": r.status, "match": names.get(r.matched.product_id)})
    wrong = []
    if parsed.intent.value != "order":
        wrong.append(f"read as {parsed.intent.value}")
    if len(got) != len(want["items"]):
        wrong.append(f"{len(got)} items, should be {len(want['items'])}")
    for g, w in zip(got, want["items"]):
        if g["quantity"] != w["quantity"]:
            wrong.append(f"quantity {g['quantity']}, should be {w['quantity']}")
        if w.get("ask"):
            if g["match"]:
                wrong.append(f"chose {g['match']}, should ask")
        elif g["match"] != w["match"]:
            wrong.append(f"{g['match'] or 'asks'}, should be {w['match']}")
    payment = parsed.payment.value if parsed.payment else None
    if payment != want["payment"]:
        wrong.append(f"payment {payment}, should be {want['payment']}")
    # An unclear item that is asked about costs a tap; a wrong product would go on the bill.
    wrong_product = any(g["match"] and g["match"] != w.get("match") for g, w in zip(got, want["items"]))
    return {"right": not wrong, "wrong": wrong, "wrong_product": wrong_product}


def customer_right(heard_name: str | None, want: dict, people: list[dict]) -> bool | None:
    if not want.get("customer"):
        return None
    r = find_customer(heard_name, people)
    return r.status == "found" and people[r.customer_id - 1]["name"] == want["customer"]


class Pace:
    """Spreads the calls out so the free Gemini limit (15 a minute) is not hit and Gemini itself is measured."""

    def __init__(self, per_minute: float):
        self.gap, self.next, self.lock = 60 / per_minute, 0.0, threading.Lock()

    def wait(self) -> None:
        with self.lock:
            start = max(self.next, time.monotonic())
            self.next = start + self.gap
        time.sleep(max(0.0, start - time.monotonic()))


def run(folder: Path, per_minute: float = 13, workers: int = 4) -> list[dict]:
    pace = Pace(per_minute)
    answers = json.loads((folder / "answers.json").read_text(encoding="utf-8"))
    products = load_catalogue()
    names = sorted({a["customer"] for a in answers.values() if a.get("customer")})
    people = [{"id": n, "name": name} for n, name in enumerate(names, start=1)]

    def one(entry):
        name, want = entry
        path = folder / name
        pace.wait()
        heard = read_voice(path.read_bytes(), MIME_BY_SUFFIX.get(path.suffix.lower(), "audio/ogg"))
        row = {"file": name, "service": heard.service, "text": heard.text, "customer": None}
        if heard.problem:
            return {**row, "right": False, "wrong": [heard.problem], "wrong_product": False}
        pace.wait()
        try:
            parsed = parse_message(heard.text)
        except ParserError as e:
            return {**row, "right": False, "wrong": [f"parser: {str(e)[:100]}"], "wrong_product": False}
        return {**row, **check(parsed, want, products),
                "customer": customer_right(parsed.customer_name, want, people)}

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, answers.items()))


def main() -> int:
    ap = argparse.ArgumentParser(description="Voice notes to draft bills, compared with the right answers.")
    ap.add_argument("folder", type=Path)
    ap.add_argument("--per-minute", type=float, default=13, help="most Gemini calls a minute (two per voice note)")
    args = ap.parse_args()
    load_env_file()
    rows = run(args.folder, args.per_minute)
    for r in rows:
        print(f"{'OK   ' if r['right'] else 'WRONG'} {r['file']} [{r['service']}] {'; '.join(r['wrong'])}")
        if not r["right"]:
            print(f"      heard: {r['text']}")
    right = sum(r["right"] for r in rows)
    named = [r["customer"] for r in rows if r["customer"] is not None]
    print(f"\nBills right: {right}/{len(rows)} ({right / len(rows):.0%}, aim {AIM:.0%})")
    print(f"Wrong product put on a bill: {sum(r['wrong_product'] for r in rows)}")
    print(f"Customers found: {sum(named)}/{len(named)}")
    return 0 if right / len(rows) >= AIM else 1


if __name__ == "__main__":
    sys.exit(main())
