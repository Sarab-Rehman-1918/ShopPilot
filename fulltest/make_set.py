"""Makes fulltest/full_test_set.json: the 50 orders of the Full test (WBS Week 4, Hannan).

30 text orders and 20 voice orders for ABC Traders (DEMO), using the demo catalogue and the three demo
customers. Products are named by model and variant (not by id), so the set works on any copy of the
demo data. Always the same 50 orders (fixed random seed). Run from the repo root:

    py fulltest/make_set.py

Only demo data: no real shop, customer or price.
"""
import csv
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "backend" / "db" / "demo"
OUT = Path(__file__).resolve().parent / "full_test_set.json"

# The three demo customers of ABC Traders (backend/db/demo/demo_data.sql). Usman is a dealer (shop).
CUSTOMERS = ["Bilal Ahmed (DEMO)", "Usman Raza (DEMO)", "Sana Iqbal (DEMO)"]
FIRST_NAME = {"Bilal Ahmed (DEMO)": "Bilal bhai", "Usman Raza (DEMO)": "Usman sahib", "Sana Iqbal (DEMO)": "Sana baji"}

# How each order is paid. Cycled over the 50 orders so every case is tested many times.
PAYMENTS = [
    "cash_full",            # shopkeeper records the whole amount in cash
    "screenshot_paid",      # customer sends a screenshot, shopkeeper taps Paid
    "credit",               # udhaar: nothing paid, the khata keeps the amount
    "cash_part",            # half now in cash, the rest stays on the khata
    "screenshot_not_paid",  # screenshot, shopkeeper taps Not paid: the khata keeps the amount
]


def products():
    rows = []
    for name in ("demo_catalogue_base.csv", "demo_catalogue_extra.csv", "demo_catalogue_appliances.csv"):
        with open(DEMO / name, encoding="utf-8", newline="") as f:
            rows += list(csv.DictReader(f))
    # Enough stock for several bills, so the test never runs out.
    ok = [r for r in rows if (r.get("stock_qty") or "").strip() and int(r["stock_qty"]) >= 4]
    return sorted(ok, key=lambda r: (r["model"], r.get("variant") or ""))


def said(r) -> str:
    """How a customer might say the item: an alias if there is one, else brand and model."""
    aliases = [a for a in (r.get("aliases") or "").split("|") if a.strip()]
    return aliases[0] if aliases else f"{r['brand']} {r['model']}".strip()


def main():
    rng = random.Random(2026)
    stock = products()
    left = {(r["model"], r.get("variant") or ""): int(r["stock_qty"]) for r in stock}
    orders = []
    for n in range(1, 51):
        voice = n > 30
        customer = CUSTOMERS[(n - 1) % 3]
        items, used = [], set()
        for _ in range(rng.choice([1, 1, 2, 2, 3])):
            for _try in range(50):
                r = rng.choice(stock)
                key = (r["model"], r.get("variant") or "")
                qty = rng.choice([1, 1, 1, 2])
                if key not in used and left[key] - qty >= 1:     # never sell the last one
                    break
            else:
                continue
            used.add(key)
            left[key] -= qty
            items.append({"model": r["model"], "variant": r.get("variant") or "", "quantity": qty,
                          "said": f"{qty} {said(r)}"})
        text = f"{FIRST_NAME[customer]} ke liye " + " aur ".join(i["said"] for i in items)
        orders.append({
            "id": f"F{n:02d}",
            "source": "whatsapp_voice" if voice else "whatsapp_text",
            "customer": customer,
            "order_text": text,
            "items": [{k: v for k, v in i.items() if k != "said"} for i in items],
            "payment": PAYMENTS[(n - 1) % len(PAYMENTS)],
            "change": n % 5 == 0,           # 1 order in 5: customer taps Change, one quantity goes up by 1
            "confirm_twice": n % 7 == 0,    # 1 in 7: Confirm tapped twice; must make only one bill
        })
    # A change adds 1 to the first item: keep that inside the stock too.
    for o in orders:
        if o["change"]:
            first = o["items"][0]
            key = (first["model"], first["variant"])
            if left[key] < 2:
                o["change"] = False
            else:
                left[key] -= 1
    data = {
        "schema_version": "1.0",
        "about": "Full test (WBS Week 4): 30 text and 20 voice orders for ABC Traders (DEMO). Demo data only. "
                 "Made by fulltest/make_set.py; run with fulltest/run_full_test.py.",
        "shop_phone": "+923000000001",
        "orders": orders,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(orders)} orders ({sum(o['source'] == 'whatsapp_text' for o in orders)} text, "
          f"{sum(o['source'] == 'whatsapp_voice' for o in orders)} voice) -> {OUT}")


if __name__ == "__main__":
    main()
