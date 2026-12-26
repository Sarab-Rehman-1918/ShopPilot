"""Full test, WhatsApp part (WBS Week 4-5, Hannan): the same orders, sent from real phones to the bot.

run_full_test.py checks the backend by calling it directly. This checks what really happened when a person
forwarded the orders on WhatsApp: did each order become the right bill, and are the stock and khata right?

Three steps, from the repo root (needs only Python):

    1. py fulltest/whatsapp_check.py sheet --name "Ayesha Test"
         The list of what to send, one row per order: what to forward, the name to type, which item to pick
         if the bot asks, what to write on Change, and what to do for the payment. Also saved as a CSV.

    2. py fulltest/whatsapp_check.py start --base https://<test server>/api/v1 --customer "Ayesha Test"
         Run it just BEFORE the first order. It writes down the stock and the customer's khata now.

       Then send the orders on WhatsApp, one at a time, in the order of the sheet.

    3. py fulltest/whatsapp_check.py check --base https://<test server>/api/v1
         Finds the bills made since step 2 and checks each against the sheet: items and quantities,
         prices and totals, confirmed with a bill number, the change, the payment, and at the end the stock
         of every product and the customer's khata.

Use --only F01,F02,... to send part of the set (the default is the 30 text orders; --voice adds the 20 voice
orders). The customer is phone B: a teammate's contact card, shared with the bot (bot/README.md), so the bill
really reaches a phone. A name inside a FORWARDED order is ignored by the bot, so every text order goes to
phone B, whatever name the order text says. A voice note recorded by the shopkeeper is his own words, so the
name in it counts: the sheet says phone B's name in the voice note instead of the demo customer's.

Cash is not paid over WhatsApp (the shopkeeper writes it on the dashboard), so on this sheet cash and part-cash
orders are left unpaid (udhaar); run_full_test.py checks cash payments. It only reads, and refuses a shop that is
not a DEMO shop. The demo password is read from FULLTEST_PASSWORD (default: the public demo password).
"""
import argparse
import csv
import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

if __package__ in (None, ""):                         # run as  py fulltest/whatsapp_check.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fulltest import run_full_test as ft  # noqa: E402

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
START = RESULTS / "whatsapp_start.json"

# What the tester does for each payment type of the set. Cash is written on the dashboard, not sent on WhatsApp.
PAY = {"screenshot_paid": "paid", "screenshot_not_paid": "not_paid"}
PAY_TEXT = {"paid": "Phone B sends any picture as the screenshot. Shop phone taps Paid.",
            "not_paid": "Phone B sends any picture as the screenshot. Shop phone taps Not paid.",
            "none": "Nothing: it stays udhaar."}


def pay_of(order) -> str:
    return PAY.get(order["payment"], "none")


def final_items(order) -> list[dict]:
    """The items after the planned Change: one more of the first item (as in run_full_test.py)."""
    items = [dict(i) for i in order["items"]]
    if order["change"]:
        items[0]["quantity"] += 1
    return items


def label(item) -> str:
    return item["model"] + (f" ({item['variant']})" if item["variant"] else "")


def pick_orders(test_set, only=None, voice=False):
    orders = test_set["orders"]
    if only:
        keep = [x.strip() for x in only.split(",") if x.strip()]
        unknown = set(keep) - {o["id"] for o in orders}
        if unknown:
            raise SystemExit(f"Not in the set: {', '.join(sorted(unknown))}")
        return [o for o in orders if o["id"] in keep]
    return [o for o in orders if voice or o["source"] == "whatsapp_text"]


# ------------------------------------------------------------------------------------------------ 1. sheet
def sheet_rows(orders, name):
    rows = []
    for n, o in enumerate(orders, 1):
        first = o["items"][0]
        voice = o["source"] == "whatsapp_voice"
        said = (f"{name} ke liye " + o["order_text"].split(" ke liye ", 1)[1]
                if voice and " ke liye " in o["order_text"] else o["order_text"])
        change = (f"{first['quantity']} ki jagah {first['quantity'] + 1} {first['model']}" if o["change"] else "")
        rows.append({
            "no": n, "id": o["id"],
            "how": "record a voice note to the bot saying" if voice else "forward",
            "order_text": said, "type_name": "only if the bot asks: " + name if voice else name,
            "if_asked_pick": "; ".join(f"{label(i)} x {i['quantity']}" for i in o["items"]),
            "confirm": "Confirm twice" if o["confirm_twice"] else "Confirm",
            "change_text": change, "payment": PAY_TEXT[pay_of(o)],
            "expected_bill": "; ".join(f"{label(i)} x {i['quantity']}" for i in final_items(o)),
        })
    return rows


# ------------------------------------------------------------------------------------------------ helpers
def login_demo(api, test_set, password):
    api.login(test_set["shop_phone"], password)
    shop = api.call("GET", "/shop")
    if not shop.get("is_demo"):
        raise SystemExit(f"{shop.get('name')} is not a DEMO shop: the Full test only runs on demo data")
    return shop


def find_customer(api, name):
    page = api.call("GET", f"/customers?search={ft.quote(name)}&page_size=50")
    hits = [c for c in page["items"] if c["name"] == name]
    if len(hits) != 1:
        raise SystemExit(f"Customer {name!r} not found (or found twice) in the demo shop. Share phone B's contact "
                         "card with the bot first and tap Haan, and use the name exactly as saved.")
    return api.call("GET", f"/customers/{hits[0]['id']}")


def product_ids(api, orders):
    out = {}
    for o in orders:
        for i in o["items"]:
            key = (i["model"], i["variant"])
            if key not in out:
                out[key] = ft.find_product(api, *key)
    return out


def bills_after(api, last_id):
    """Every bill with an id above last_id, oldest first, with its lines."""
    found, page = [], 1
    while True:
        out = api.call("GET", f"/bills?page={page}&page_size=100")
        new = [b for b in out["items"] if b["id"] > last_id]
        found += new
        if len(new) < len(out["items"]) or page * out["page_size"] >= out["total"]:
            break
        page += 1
    return [api.call("GET", f"/bills/{b['id']}") for b in sorted(found, key=lambda b: b["id"])]


# ------------------------------------------------------------------------------------------------ 2. start
def start(api, test_set, orders, customer_name, password):
    login_demo(api, test_set, password)
    cust = find_customer(api, customer_name)
    pid_of = product_ids(api, orders)
    newest = api.call("GET", "/bills?page=1&page_size=1")["items"]
    return {"made_at": time.strftime("%Y-%m-%d %H:%M:%S"), "customer": {"id": cust["id"], "name": cust["name"]},
            "khata": str(ft.balance(api, cust["id"])), "last_bill_id": newest[0]["id"] if newest else 0,
            "orders": [o["id"] for o in orders],
            "stock": {str(pid): ft.product(api, pid)["stock_qty"] for pid in sorted(set(pid_of.values()))}}


# ------------------------------------------------------------------------------------------------ 3. check
def qty_of(bill):
    out = {}
    for line in bill["lines"]:
        out[line["product_id"]] = out.get(line["product_id"], 0) + line["quantity"]
    return out


def check(api, test_set, snap, password):
    shop = login_demo(api, test_set, password)
    orders = [o for o in test_set["orders"] if o["id"] in set(snap["orders"])]
    orders.sort(key=lambda o: snap["orders"].index(o["id"]))
    cust = api.call("GET", f"/customers/{snap['customer']['id']}")
    pid_of = product_ids(api, orders)
    bills = bills_after(api, snap["last_bill_id"])
    used, rows = set(), []

    for o in orders:
        want = {}
        for i in final_items(o):
            pid = pid_of[(i["model"], i["variant"])]
            want[pid] = want.get(pid, 0) + i["quantity"]
        row = {"id": o["id"], "order_text": o["order_text"], "expected_bill": "; ".join(
            f"{label(i)} x {i['quantity']}" for i in final_items(o)), "payment": pay_of(o)}
        bill = next((b for b in bills if b["id"] not in used and b["status"] != "cancelled"
                     and b["customer"] and b["customer"]["id"] == cust["id"] and qty_of(b) == want), None)
        if bill is None:
            near = next((b for b in bills if b["id"] not in used and b["customer"]
                         and b["customer"]["id"] == cust["id"]), None)
            row.update(result="Fail", problems="no bill with exactly these items and quantities"
                       + (f" (next unchecked bill {near['id']} has: " + "; ".join(
                           f"{ln['model']} x {ln['quantity']}" for ln in near["lines"]) + ")" if near else ""))
            rows.append(row)
            continue
        used.add(bill["id"])
        c = ft.Checks()
        prod = {pid: ft.product(api, pid) for pid in want}
        total = ft.check_lines(c, bill, want, prod, cust, shop, "bill")
        c.eq("status", bill["status"], "confirmed")
        c.eq("has a bill number", bill["bill_no"] is not None, True)
        c.eq("changes", bill["change_count"], 1 if o["change"] else 0)
        paid = total if pay_of(o) == "paid" else Decimal(0)
        c.eq("paid", bill["paid"], paid)
        c.eq("payment status", bill["payment_status"], "paid" if paid else "unpaid")
        row.update(bill_id=bill["id"], bill_no=bill["bill_no"], total=total, paid=bill["paid"], checks=c.count,
                   result="Pass" if not c.failed else "Fail", problems=" | ".join(c.failed))
        rows.append(row)

    # Stock and khata at the end, from every bill made since the start (also ones that are not on the sheet)
    confirmed = [b for b in bills if b["status"] == "confirmed"]
    extra = [b for b in bills if b["id"] not in used]
    end = {"stock": [], "khata": None, "extra_bills": [f"{b['id']} ({b['status']})" for b in extra]}
    for pid_s, before in snap["stock"].items():
        pid = int(pid_s)
        now = ft.product(api, pid)
        if before is None:
            continue                                     # stock not tracked for this product
        sold = sum(qty_of(b).get(pid, 0) for b in confirmed)
        end["stock"].append({"model": now["model"], "before": before, "sold": sold, "now": now["stock_qty"],
                             "ok": now["stock_qty"] == before - sold})
    mine = [b for b in confirmed if b["customer"] and b["customer"]["id"] == cust["id"]]
    want_khata = ft.d(snap["khata"]) + sum((ft.d(b["total"]) - ft.d(b["paid"]) for b in mine), Decimal(0))
    now_khata = ft.balance(api, cust["id"])
    end["khata"] = {"before": snap["khata"], "expected": str(want_khata), "now": str(now_khata),
                    "ok": now_khata == want_khata}
    return rows, end


FIELDS = ["id", "order_text", "expected_bill", "payment", "bill_id", "bill_no", "total", "paid", "checks", "result",
          "problems"]


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig: opens right in Excel
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=["sheet", "start", "check"])
    ap.add_argument("--base", default="http://127.0.0.1:8000/api/v1", help="backend address, ending in /api/v1")
    ap.add_argument("--set", default=str(HERE / "full_test_set.json"), help="the test orders")
    ap.add_argument("--only", default=None, help="only these order ids, e.g. F01,F02")
    ap.add_argument("--voice", action="store_true", help="also the 20 voice orders (when the bot takes voice notes)")
    ap.add_argument("--name", default="<phone B's name>", help="sheet: the name to type (phone B's customer)")
    ap.add_argument("--customer", default=None, help="start: phone B's customer name, exactly as saved")
    ap.add_argument("--snapshot", default=str(START), help="where start saves and check reads the starting numbers")
    args = ap.parse_args(argv)
    test_set = json.loads(Path(args.set).read_text(encoding="utf-8"))
    password = os.environ.get("FULLTEST_PASSWORD", "demo-password")
    stamp = time.strftime("%Y%m%d_%H%M%S")

    if args.step == "sheet":
        rows = sheet_rows(pick_orders(test_set, args.only, args.voice), args.name)
        out = RESULTS / f"whatsapp_sheet_{stamp}.csv"
        write_csv(out, rows, list(rows[0]))
        for r in rows:
            print(f"\n{r['no']:>2}. {r['id']}  {r['how']}:  {r['order_text']}\n    type the name: {r['type_name']}"
                  f"\n    if the bot asks, pick: {r['if_asked_pick']}\n    phone B: "
                  + (f"tap Change, write \"{r['change_text']}\", then {r['confirm']} on the new invoice"
                     if r["change_text"] else r["confirm"]) + f"\n    payment: {r['payment']}")
        print(f"\n{len(rows)} orders. Sheet: {out}")
        return 0

    if args.step == "start":
        if not args.customer:
            raise SystemExit("Give --customer: phone B's customer name, exactly as saved in the demo shop")
        snap = start(ft.Api(args.base), test_set, pick_orders(test_set, args.only, args.voice), args.customer, password)
        Path(args.snapshot).parent.mkdir(parents=True, exist_ok=True)
        Path(args.snapshot).write_text(json.dumps(snap, indent=1), encoding="utf-8")
        print(f"Start written down at {snap['made_at']}: {len(snap['orders'])} orders, customer "
              f"{snap['customer']['name']} (khata Rs {snap['khata']}), {len(snap['stock'])} products. Now send the orders.")
        return 0

    snap_path = Path(args.snapshot)
    if not snap_path.exists():
        raise SystemExit("Run the start step first (before sending the orders)")
    rows, end = check(ft.Api(args.base), test_set, json.loads(snap_path.read_text(encoding="utf-8")), password)
    out = RESULTS / f"whatsapp_check_{stamp}.csv"
    write_csv(out, rows, FIELDS)
    for r in rows:
        print(f"{r['id']} {r['result']:4}  bill {r.get('bill_no') or '-'}  Rs {r.get('total', '-')}  {r.get('problems', '')}")
    bad_stock = [s for s in end["stock"] if not s["ok"]]
    for s in bad_stock:
        print(f"STOCK WRONG  {s['model']}: was {s['before']}, sold {s['sold']}, now {s['now']}")
    k = end["khata"]
    print(f"Khata: was Rs {k['before']}, should be Rs {k['expected']}, is Rs {k['now']}  ->  {'OK' if k['ok'] else 'WRONG'}")
    if end["extra_bills"]:
        print("Bills not on the sheet (a test bill, or an order that went wrong):", ", ".join(end["extra_bills"]))
    passed = sum(r["result"] == "Pass" for r in rows)
    ok = passed == len(rows) and not bad_stock and k["ok"]
    print(f"\n{passed} of {len(rows)} orders passed; stock {'OK' if not bad_stock else 'WRONG'}; "
          f"khata {'OK' if k['ok'] else 'WRONG'}. Results: {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
