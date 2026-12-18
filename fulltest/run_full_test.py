"""Full test (WBS Week 4, Hannan): 50 orders from forward to confirm, payment and delivery.

For each order in full_test_set.json (30 text, 20 voice) it does what the bot will do, through the
backend API: save the order, make the draft bill, send it, (sometimes) a Change, Confirm (sometimes
tapped twice), the payment (cash, part cash, udhaar, or a screenshot marked Paid / Not paid) and
delivery. After every step it checks, with its own sums, that:

  - each line's price, discount and total are right, and the bill total adds up;
  - stock goes down by exactly the quantity sold, once (also when Confirm is tapped twice);
  - the khata goes up by the bill total at Confirm and down by the money really received.

Every number is also written to a CSV, so the stock and khata can be checked by hand.

Until the bot and the parser are on the test server, this tests the backend part of the flow. The
parser's answer is taken from the test set, as if it read every order right.

Run it from the repo root (it needs only Python, no extra packages):

    py fulltest/run_full_test.py                                    # your own computer (127.0.0.1:8000)
    py fulltest/run_full_test.py --base https://<test server>/api/v1 --yes

It refuses to run on a shop that is not a DEMO shop. On a shared server it needs --yes, because it adds
50 bills and takes stock out of the demo shop; reset the demo data afterwards (backend/README.md).
The demo password is read from FULLTEST_PASSWORD (default: the public demo password).
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from urllib.parse import quote, urlparse

HERE = Path(__file__).resolve().parent
CENT = Decimal("0.01")


def d(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


class ApiError(Exception):
    def __init__(self, status, body):
        super().__init__(f"{status}: {body}")
        self.status, self.body = status, body


class Api:
    """The backend over HTTP. base ends with /api/v1. Tests swap in a TestClient (see tests/)."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.token = None

    def send(self, method, path, body):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method)
        req.add_header("Accept", "application/json")
        if data is not None:
            req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw.decode(errors="replace")

    def call(self, method, path, body=None, expect=(200, 201)):
        status, out = self.send(method, path, body)
        if status not in expect:
            raise ApiError(status, out)
        return out

    def login(self, phone, password):
        self.token = self.call("POST", "/auth/login", {"phone": phone, "password": password})["access_token"]


class Checks:
    """Collects the result of every check for one order."""

    def __init__(self):
        self.failed = []
        self.count = 0

    def eq(self, what, got, want):
        self.count += 1
        if isinstance(want, (int, float, Decimal)) and got is not None and not isinstance(got, bool):
            same = abs(d(got) - d(want)) <= CENT / 2
        else:
            same = got == want
        if not same:
            self.failed.append(f"{what}: got {got}, expected {want}")
        return same


# ------------------------------------------------------------------------------------------------
def find_customer(api, name):
    page = api.call("GET", f"/customers?search={quote(name)}&page_size=50")
    hits = [c for c in page["items"] if c["name"] == name]
    if len(hits) != 1:
        raise SystemExit(f"Customer {name!r} not found (or found twice) in this shop: load the demo data first")
    return api.call("GET", f"/customers/{hits[0]['id']}")


def find_product(api, model, variant):
    page = api.call("GET", f"/products?search={quote(model)}&page_size=100")
    hits = [p for p in page["items"] if p["model"] == model and (p.get("variant") or "") == variant]
    if len(hits) != 1:
        raise SystemExit(f"Product {model!r} {variant!r} not found (or found twice) in this shop")
    return hits[0]["id"]


def product(api, pid):
    return api.call("GET", f"/products/{pid}")


def balance(api, customer_id):
    return d(api.call("GET", f"/customers/{customer_id}/khata")["balance"])


def check_lines(c, bill, want_qty, prod, cust, shop, step):
    """Price, discount and totals, worked out here from the product and the customer."""
    pct = cust["discount_pct"]
    if pct is None:
        pct = shop["default_discount_shop_pct"] if cust["customer_type"] == "shop" else shop["default_discount_regular_pct"]
    pct = Decimal(str(pct))
    total = Decimal(0)
    c.eq(f"{step}: number of lines", len(bill["lines"]), len(want_qty))
    for line in bill["lines"]:
        pid = line["product_id"]
        p = prod[pid]
        rate = p["wholesale_price"] if cust["customer_type"] == "shop" and p["wholesale_price"] is not None else p["retail_price"]
        qty = want_qty.get(pid)
        c.eq(f"{step}: line {line['line_no']} quantity", line["quantity"], qty)
        c.eq(f"{step}: line {line['line_no']} rate", line["unit_price"], rate)
        disc = d(Decimal(qty or 0) * Decimal(str(rate)) * pct / 100)
        c.eq(f"{step}: line {line['line_no']} discount", line["discount_amount"], disc)
        c.eq(f"{step}: line {line['line_no']} total", line["line_total"], d(Decimal(qty or 0) * Decimal(str(rate)) - disc))
        c.eq(f"{step}: line {line['line_no']} needs no check", line["needs_review"], False)
        total += d(Decimal(qty or 0) * Decimal(str(rate)) - disc)
    c.eq(f"{step}: bill total", bill["total"], total)
    return d(total)


def run_order(api, o, run_id, shop, customers, pid_of):
    c = Checks()
    cust = customers[o["customer"]]
    qty = {pid_of[(i["model"], i["variant"])]: i["quantity"] for i in o["items"]}
    prod = {pid: product(api, pid) for pid in qty}
    stock_before = {pid: prod[pid]["stock_qty"] for pid in qty}
    khata_before = balance(api, cust["id"])
    row = {"id": o["id"], "type": "voice" if o["source"] == "whatsapp_voice" else "text", "customer": o["customer"],
           "order_text": o["order_text"], "payment": o["payment"], "khata_before": khata_before}

    # 1. The shopkeeper forwards the order and types the name (the bot saves it)
    order = api.call("POST", "/orders", {"source": o["source"], "order_text": o["order_text"],
                                         "customer_name_typed": o["customer"].split(" (")[0],
                                         "wa_message_id": f"wamid.FULLTEST.{run_id}.{o['id']}"})
    # 2. The parser and the matchers answer; the draft bill is made
    bill = api.call("POST", f"/orders/{order['id']}/draft-bill",
                    {"customer_id": cust["id"],
                     "items": [{"product_id": pid_of[(i["model"], i["variant"])], "text": f"{i['quantity']} {i['model']}",
                                "quantity": i["quantity"], "match_confidence": 0.95} for i in o["items"]]})
    row["bill_id"] = bill["id"]
    c.eq("draft: status", bill["status"], "draft")
    total = check_lines(c, bill, qty, prod, cust, shop, "draft")

    # 3. The invoice goes to the customer
    bill = api.call("POST", f"/bills/{bill['id']}/send")
    c.eq("send: status", bill["status"], "sent")

    # 4. Sometimes the customer taps Change: one more of the first item, then a new invoice
    if o["change"]:
        first = pid_of[(o["items"][0]["model"], o["items"][0]["variant"])]
        qty[first] += 1
        bill = api.call("PATCH", f"/bills/{bill['id']}",
                        {"lines": [{"product_id": pid, "quantity": q} for pid, q in qty.items()],
                         "customer_change_request": True})
        c.eq("change: change count", bill["change_count"], 1)
        bill = api.call("POST", f"/bills/{bill['id']}/send")
        c.eq("change: sent again", bill["status"], "sent")
        total = check_lines(c, bill, qty, prod, cust, shop, "change")
    row["quantities"] = "; ".join(f"{prod[pid]['display_name']} x {q}" for pid, q in qty.items())
    row["total"] = total

    # 5. The customer taps Confirm (sometimes twice)
    conf = api.call("POST", f"/bills/{bill['id']}/confirm")
    c.eq("confirm: first tap is new", conf["already_confirmed"], False)
    if o["confirm_twice"]:
        again = api.call("POST", f"/bills/{bill['id']}/confirm")
        c.eq("confirm: second tap changes nothing", again["already_confirmed"], True)
        c.eq("confirm: same bill number", again["bill_no"], conf["bill_no"])
    row["bill_no"] = conf["bill_no"]

    stock_after = {pid: product(api, pid)["stock_qty"] for pid in qty}
    for pid in qty:
        if stock_before[pid] is not None:          # stock not tracked: nothing to take out
            c.eq(f"stock {prod[pid]['model']}", stock_after[pid], stock_before[pid] - qty[pid])
    row["stock_before"] = "; ".join(f"{prod[pid]['model']}: {stock_before[pid]}" for pid in qty)
    row["stock_after"] = "; ".join(f"{prod[pid]['model']}: {stock_after[pid]}" for pid in qty)
    khata_confirm = balance(api, cust["id"])
    c.eq("khata after confirm", khata_confirm, khata_before + total)
    row["khata_after_confirm"] = khata_confirm

    # 6. Payment
    paid = Decimal(0)
    if o["payment"] in ("cash_full", "cash_part"):
        paid = total if o["payment"] == "cash_full" else d(total / 2)
        out = api.call("POST", f"/bills/{bill['id']}/payments", {"method": "cash", "amount": float(paid)})
        c.eq("cash: customer balance", out["customer_balance"], khata_before + total - paid)
    elif o["payment"] in ("screenshot_paid", "screenshot_not_paid"):
        shot = api.call("POST", f"/bills/{bill['id']}/payments",
                        {"method": "bank_transfer", "proof_media_id": f"FULLTEST-{run_id}-{o['id']}"})
        c.eq("screenshot: waits for the shopkeeper", shot["payment"]["status"], "pending_check")
        c.eq("screenshot: amount is the amount due", shot["payment"]["amount"], total)
        c.eq("screenshot: khata unchanged until Paid", balance(api, cust["id"]), khata_before + total)
        result = "paid" if o["payment"] == "screenshot_paid" else "not_paid"
        out = api.call("POST", f"/payments/{shot['payment']['id']}/check", {"result": result})
        c.eq("screenshot: checked", out["payment"]["status"], "confirmed" if result == "paid" else "rejected")
        paid = total if result == "paid" else Decimal(0)
    bill_now = api.call("GET", f"/bills/{bill['id']}")
    c.eq("payment: paid on the bill", bill_now["paid"], paid)
    c.eq("payment: due on the bill", bill_now["due"], total - paid)
    c.eq("payment: status", bill_now["payment_status"],
         "paid" if paid == total else ("partial" if paid > 0 else "unpaid"))
    khata_end = balance(api, cust["id"])
    c.eq("khata after payment", khata_end, khata_before + total - paid)
    row["paid"], row["khata_after_payment"] = paid, khata_end

    # 7. Delivered (and a second Delivered is refused)
    done = api.call("POST", f"/bills/{bill['id']}/deliver")
    c.eq("deliver: delivered", done["is_delivered"], True)
    status, _ = api.send("POST", f"/bills/{bill['id']}/deliver", None)
    c.eq("deliver: second time refused", status, 409)
    c.eq("deliver: stock unchanged", {pid: product(api, pid)["stock_qty"] for pid in qty}, stock_after)
    c.eq("deliver: khata unchanged", balance(api, cust["id"]), khata_end)

    row["checks"] = c.count
    row["result"] = "Pass" if not c.failed else "Fail"
    row["problems"] = " | ".join(c.failed)
    return row


def run(api, test_set, password, log=print):
    api.login(test_set["shop_phone"], password)
    shop = api.call("GET", "/shop")
    if not shop.get("is_demo"):
        raise SystemExit(f"{shop.get('name')} is not a DEMO shop: the Full test only runs on demo data")
    run_id = time.strftime("%Y%m%d%H%M%S")
    customers = {name: find_customer(api, name) for name in {o["customer"] for o in test_set["orders"]}}
    pid_of = {}
    for o in test_set["orders"]:
        for i in o["items"]:
            key = (i["model"], i["variant"])
            if key not in pid_of:
                pid_of[key] = find_product(api, *key)
    rows = []
    for o in test_set["orders"]:
        try:
            row = run_order(api, o, run_id, shop, customers, pid_of)
        except ApiError as e:
            row = {"id": o["id"], "type": "voice" if o["source"] == "whatsapp_voice" else "text",
                   "customer": o["customer"], "order_text": o["order_text"], "payment": o["payment"],
                   "result": "Fail", "problems": f"API error {e.status}: {json.dumps(e.body)[:300]}"}
        rows.append(row)
        log(f"{row['id']} {row['type']:5} {row.get('result')}  bill {row.get('bill_no', '-')}"
            f"  Rs {row.get('total', '-')}  {row.get('problems', '')}")
    return rows


FIELDS = ["id", "type", "customer", "order_text", "quantities", "payment", "bill_id", "bill_no", "total", "paid",
          "stock_before", "stock_after", "khata_before", "khata_after_confirm", "khata_after_payment",
          "checks", "result", "problems"]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="http://127.0.0.1:8000/api/v1", help="backend address, ending in /api/v1")
    ap.add_argument("--set", default=str(HERE / "full_test_set.json"), help="the test orders")
    ap.add_argument("--out", default=None, help="results CSV (default: fulltest/results/full_test_<time>.csv)")
    ap.add_argument("--only", default=None, help="run only these order ids, e.g. F01,F02")
    ap.add_argument("--yes", action="store_true", help="needed on a server that is not this computer")
    args = ap.parse_args()

    host = urlparse(args.base).hostname or ""
    test_set = json.loads(Path(args.set).read_text(encoding="utf-8"))
    if args.only:
        keep = set(args.only.split(","))
        test_set["orders"] = [o for o in test_set["orders"] if o["id"] in keep]
    n = len(test_set["orders"])
    if host not in ("localhost", "127.0.0.1") and not args.yes:
        raise SystemExit(f"This adds {n} bills to the demo shop on {host} and takes their stock out. "
                         "Add --yes to go ahead, and reset the demo data afterwards.")

    rows = run(Api(args.base), test_set, os.environ.get("FULLTEST_PASSWORD", "demo-password"))
    out = Path(args.out) if args.out else HERE / "results" / f"full_test_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig: opens right in Excel
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    passed = sum(r["result"] == "Pass" for r in rows)
    print(f"\n{passed} of {len(rows)} orders passed, {sum(r.get('checks', 0) for r in rows)} checks. Results: {out}")
    sys.exit(0 if passed == len(rows) else 1)


if __name__ == "__main__":
    main()
