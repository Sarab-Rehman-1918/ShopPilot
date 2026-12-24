"""Demo check (WBS Week 6, "Demo dry run", Hannan): is the demo server ready, with clean demo data?

Run it after the morning reset (docs/RUNBOOK.md section 4) and before each run of the demo:

    py fulltest/demo_check.py https://<demo server>

It checks the server (server/launch_check.py, test-server rules, but the bot must be on), then logs in
to the two demo shops and checks they look exactly as after a reset:
  ABC Traders (DEMO): 3 bills - Bilal confirmed as no. 1, part paid, delivered; Usman sent and waiting;
                      Sana draft with one flagged line.
  XYZ Electronics (DEMO): no bills (it shows shops never see each other's data).
If ABC has more bills, a rehearsal was not cleaned up: reset again.
It only reads (and logs in). The demo password is read from DEMO_PASSWORD (default: the public one).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fulltest.run_full_test import Api, ApiError  # noqa: E402
from server import launch_check  # noqa: E402

ABC, XYZ = "+923000000001", "+923000000002"
PASS, FAIL = launch_check.PASS, launch_check.FAIL


def demo_data(api_for, password):
    """Checks of the demo shops. api_for(phone) gives a logged-in Api."""
    out = []

    def add(ok, what, detail=""):
        out.append((PASS if ok else FAIL, what, detail))

    try:
        abc = api_for(ABC, password)
    except ApiError as e:
        return [(FAIL, "Log in to ABC Traders (DEMO)", f"HTTP {e.status}: reset the demo data (RUNBOOK case D)")]
    shop = abc.call("GET", "/shop")
    add(shop.get("is_demo") is True, "ABC Traders is a demo shop", shop.get("name", ""))
    bills = abc.call("GET", "/bills?page_size=100")
    by_name = {}
    for b in bills["items"]:
        by_name.setdefault((b.get("customer") or {}).get("name", ""), []).append(b)
    add(bills["total"] == 3, "ABC has exactly the 3 demo bills",
        f"{bills['total']} bills" + ("" if bills["total"] == 3 else ": reset the demo data"))
    bilal = (by_name.get("Bilal Ahmed (DEMO)") or [{}])[0]
    add(bilal.get("status") == "confirmed" and bilal.get("bill_no") == 1 and bilal.get("is_delivered") is True
        and bilal.get("payment_status") == "partial",
        "Bilal: bill no. 1 confirmed, part paid, delivered",
        f"{bilal.get('status')}, no. {bilal.get('bill_no')}, {bilal.get('payment_status')}, delivered {bilal.get('is_delivered')}")
    usman = (by_name.get("Usman Raza (DEMO)") or [{}])[0]
    add(usman.get("status") == "sent", "Usman: invoice sent, waiting for Confirm",
        f"{usman.get('status')}" + (" (more than 24 hours since the reset?)" if usman.get("status") == "expired" else ""))
    sana = (by_name.get("Sana Iqbal (DEMO)") or [{}])[0]
    add(sana.get("status") == "draft" and sana.get("needs_review") is True, "Sana: draft with a flagged line",
        f"{sana.get('status')}, flagged {sana.get('needs_review')}")
    try:
        xyz = api_for(XYZ, password)
        n = xyz.call("GET", "/bills?page_size=1")["total"]
        add(n == 0, "XYZ Electronics has no bills", f"{n} bills")
        seen = xyz.call("GET", f"/bills/{bilal['id']}", expect=(200, 404)) if bilal.get("id") else {}
        add(not seen or seen.get("customer") is None, "XYZ cannot open ABC's bill", "")
    except ApiError as e:
        add(False, "Log in to XYZ Electronics (DEMO)", f"HTTP {e.status}")
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Is the demo server ready, with clean demo data?")
    ap.add_argument("base", help="the demo server address, e.g. https://shoppilot-....azurewebsites.net")
    args = ap.parse_args(argv)
    base = args.base.rstrip("/")
    rows = launch_check.check(base, test_server=True)
    rows = [(FAIL if what == "WhatsApp bot is on" and r != PASS else r, what, d) for r, what, d in rows]

    def api_for(phone, password):
        api = Api(base + "/api/v1")
        api.login(phone, password)
        return api

    if all(r != FAIL for r, what, _ in rows if what in ("Server answers /health", "Database answers")):
        rows += demo_data(api_for, os.environ.get("DEMO_PASSWORD", "demo-password"))
    width = max(len(w) for _, w, _ in rows)
    for r, what, detail in rows:
        print(f"{r}  {what:<{width}}  {detail}")
    fails = sum(r == FAIL for r, _, _ in rows)
    print(f"\n{'READY for the demo' if not fails else f'NOT READY: {fails} to fix'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
