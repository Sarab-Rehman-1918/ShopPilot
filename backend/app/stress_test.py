"""Stress test (WBS Week 5: Backend fixes, "Add a stress test").

Many orders and Confirm taps at the same moment, then a check that nothing went wrong:
  - every bill got exactly ONE number, no number twice, no gaps (even with every Confirm tapped twice at once)
  - stock went down by exactly the number of pieces sold
  - the customer's khata went up by exactly the bills minus the cash paid
  - a repeated WhatsApp message made no second order
  - no server error (5xx); and how fast the answers were (median, 95% and slowest)

Run it against a RUNNING server and a DEMO shop only (it refuses a real shop: it makes real bills):
    python -m app.stress_test --url http://127.0.0.1:8000 --bills 40 --workers 8
    python -m app.stress_test --url https://<test server> --phone 0300-0000001 --password <demo password>
It needs nothing else; run it from inside backend/. The automatic test test_stress.py runs the same code.
"""
import argparse
import random
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

API = "/api/v1"


class Run:
    def __init__(self, make_client, phone: str, password: str):
        self._make, self._local = make_client, threading.local()
        self.times, self.server_errors, self._lock = [], [], threading.Lock()
        r = self._client().post(f"{API}/auth/login", json={"phone": phone, "password": password})
        if r.status_code != 200:
            raise SystemExit(f"Login failed ({r.status_code}): {r.text[:200]}")
        self.headers = {"Authorization": "Bearer " + r.json()["access_token"]}

    def _client(self):
        if not hasattr(self._local, "c"):
            self._local.c = self._make()
        return self._local.c

    def call(self, method: str, path: str, **kw) -> httpx.Response:
        t = time.perf_counter()
        r = self._client().request(method, API + path, headers=self.headers, **kw)
        with self._lock:
            self.times.append(time.perf_counter() - t)
            if r.status_code >= 500:
                self.server_errors.append(f"{method} {path} -> {r.status_code}")
        return r


def run(make_client, phone: str, password: str, bills: int = 40, workers: int = 8, cash: float = 100.0) -> dict:
    s = Run(make_client, phone, password)
    shop = s.call("GET", "/shop").json()
    if not shop.get("is_demo"):
        raise SystemExit(f'"{shop.get("name")}" is a REAL shop. The stress test only runs on a demo shop.')
    if shop.get("monthly_bill_limit") is not None:
        used = s.call("GET", "/reports/summary?period=month").json()["bills_confirmed"]
        if used + bills > shop["monthly_bill_limit"]:
            raise SystemExit(f"This shop's limit is {shop['monthly_bill_limit']} bills a month and {used} are used: "
                             f"use --bills {max(shop['monthly_bill_limit'] - used, 0)} or fewer, or another demo shop.")

    customer = next((c for c in s.call("GET", "/customers?page_size=100").json()["items"]
                     if c["phone"] and c["consent_status"] == "opted_in"), None)
    product = next((p for p in s.call("GET", "/products?page_size=100").json()["items"]
                    if p["stock_qty"] is not None and p["unit"] != "job"), None)
    if customer is None or product is None:
        raise SystemExit("The shop needs a customer who agreed to WhatsApp and a counted product (run seed_demo).")
    stock0 = s.call("GET", f"/products/{product['id']}").json()["stock_qty"]
    bal0 = s.call("GET", f"/customers/{customer['id']}/khata").json()["balance"]
    tag = f"STRESS-{int(time.time() * 1000)}-{random.randint(1000, 9999)}"

    def make_bill(i: int):
        wa = f"wamid.{tag}-{i}"
        o = s.call("POST", "/orders", json={"source": "whatsapp_text", "order_text": f"stress test order {i}",
                                            "wa_message_id": wa, "customer_name_typed": customer["name"]})
        dup = s.call("POST", "/orders", json={"source": "whatsapp_text", "order_text": "same message again",
                                              "wa_message_id": wa}) if i % 5 == 0 else None
        d = s.call("POST", f"/orders/{o.json()['id']}/draft-bill", json={
            "customer_id": customer["id"],
            "items": [{"product_id": product["id"], "text": product["display_name"], "quantity": 1,
                       "match_confidence": 1}]})
        bill = d.json()
        s.call("POST", f"/bills/{bill['id']}/send")
        return bill["id"], bill["total"], (dup.status_code if dup is not None else None)

    started = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        made = list(pool.map(make_bill, range(bills)))
        taps = [b for b, _, _ in made for _ in range(2)]          # every Confirm tapped twice ...
        random.shuffle(taps)                                       # ... at the same time as other bills
        answers = list(pool.map(lambda b: (b, s.call("POST", f"/bills/{b}/confirm").json()), taps))
        paid = list(pool.map(lambda b: s.call("POST", f"/bills/{b}/payments",
                                              json={"amount": cash, "method": "cash"}).status_code,
                             [b for b, _, _ in made[::4]]))
    seconds = time.perf_counter() - started

    by_bill = {}
    for b, a in answers:
        by_bill.setdefault(b, []).append(a)
    numbers = sorted(a[0]["bill_no"] for a in by_bill.values())
    total = round(sum(t for _, t, _ in made), 2)
    cash_in = round(cash * sum(1 for c in paid if c == 201), 2)
    stock1 = s.call("GET", f"/products/{product['id']}").json()["stock_qty"]
    bal1 = s.call("GET", f"/customers/{customer['id']}/khata").json()["balance"]

    checks = {
        "every bill confirmed once": len(by_bill) == bills and all(
            sorted(x["already_confirmed"] for x in a) == [False, True] and len({x["bill_no"] for x in a}) == 1
            for a in by_bill.values()),
        "no bill number twice": len(set(numbers)) == len(numbers) == bills,
        "bill numbers have no gaps": numbers == list(range(numbers[0], numbers[0] + bills)) if numbers else False,
        "stock went down exactly": stock1 == stock0 - bills,
        "khata is exactly right": round(bal1 - bal0, 2) == round(total - cash_in, 2),
        "repeated WhatsApp message refused": all(d in (None, 409) for _, _, d in made),
        "cash payments saved": all(c == 201 for c in paid),
        "no server errors": not s.server_errors,
    }
    times = sorted(s.times)
    return {
        "shop": shop["name"], "bills": bills, "workers": workers, "requests": len(times),
        "seconds": round(seconds, 2),
        "answer_time_ms": {"median": round(statistics.median(times) * 1000),
                           "p95": round(times[int(len(times) * 0.95) - 1] * 1000), "slowest": round(times[-1] * 1000)},
        "bill_numbers": f"{numbers[0]}-{numbers[-1]}" if numbers else None,
        "checks": checks, "server_errors": s.server_errors[:10], "passed": all(checks.values()),
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.stress_test", description="Stress test a running ShopPilot server.")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--phone", default="0300-0000001", help="demo shop owner (default: ABC Traders (DEMO))")
    ap.add_argument("--password", default=None, help="default: DEMO_PASSWORD from .env")
    ap.add_argument("--bills", type=int, default=40)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args(argv[1:])
    if a.password is None:
        from .config import settings
        a.password = settings.demo_password
    result = run(lambda: httpx.Client(base_url=a.url, timeout=60), a.phone, a.password, a.bills, a.workers)
    print(f"Stress test on {result['shop']}: {result['bills']} bills, {result['workers']} at a time, "
          f"{result['requests']} requests in {result['seconds']} s")
    t = result["answer_time_ms"]
    print(f"Answer time: median {t['median']} ms, 95% under {t['p95']} ms, slowest {t['slowest']} ms")
    for name, ok in result["checks"].items():
        print(f"  {'OK  ' if ok else 'FAIL'}  {name}")
    for e in result["server_errors"]:
        print("  server error: " + e)
    print("PASSED" if result["passed"] else "FAILED")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
