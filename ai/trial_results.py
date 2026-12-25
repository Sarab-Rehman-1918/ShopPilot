"""
ai/trial_results.py - measures the team trial from the database: bills made, items and customers matched
correctly, voice use, time from order to payment, and message cost per bill and per contact.

    py -m ai.trial_results --shop "ABC Traders (DEMO)" --from 2026-12-30 --to 2027-01-02
    py -m ai.trial_results ... --sheet ai/trial/check.csv      also writes a sheet to check by hand
    py -m ai.trial_results ... --checked ai/trial/check.csv    counts the yes/no written in that sheet
    py -m ai.trial_results ... --contacts ai/trial/contacts.csv   who "Customer 1", "Customer 2" ... are
    py -m ai.trial_results ... --meta-bill 350                 compares with the total of Meta's billing page (Rs)

Run from the repo root with DATABASE_URL (and JWT_SECRET) set, as for the backend. It only reads the
database. Both dates are included, in Pakistan time. The report holds no names or phone numbers; the
sheet and the contacts file do, so ai/trial/ is not kept in git.

How "right" is worked out without the sheet: the matcher is run again on what the parser read, and its
product is compared with the products on the confirmed bill. The customer confirmed that bill, so it is
taken as the truth. A mistake that nobody noticed is only found with the sheet.
"""

import argparse
import csv
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import median

from ai.customer_finder import find_customer
from ai.parser_schema import OrderItem
from ai.product_matcher import Product, match_item

SHEET_FIELDS = ["order", "source", "message", "customer typed", "customer on bill", "item on bill", "quantity",
                "customer right", "item right"]
CONTACT_FIELDS = ["contact", "name", "phone", "messages sent", "charged", "cost Rs"]
MOST_CONTACTS = 20                      # rows in the report; the contacts file has all of them
RANGE = """>= (CAST(:start AS date)::timestamp AT TIME ZONE 'Asia/Karachi')
           AND {col} < ((CAST(:end AS date) + 1)::timestamp AT TIME ZONE 'Asia/Karachi')"""


# ------------------------------------------------------------------------------- reading
def load(conn, shop: str, start: date, end: date) -> dict:
    """Everything the report needs, as plain lists of dicts."""
    from sqlalchemy import text

    def rows(sql, **more):
        return [dict(r) for r in conn.execute(text(sql), {"s": shop_id, "start": start, "end": end, **more}).mappings()]

    shop_id = conn.execute(text("SELECT id FROM shops WHERE name = :n"), {"n": shop}).scalar()
    if shop_id is None:
        raise SystemExit(f"No shop is called '{shop}'.")
    between = RANGE.format(col="created_at")
    orders = rows(f"""
        SELECT id, source, order_text, customer_name_typed, parsed, status, created_at FROM orders
        WHERE shop_id = :s AND created_at {between} ORDER BY id""")
    ids = [o["id"] for o in orders]
    bills = rows("""
        SELECT b.id, b.order_id, b.bill_no, b.status, b.total, b.change_count, b.customer_id, c.name AS customer,
               b.confirmed_at, b.delivered_at, ps.payment_status,
               (SELECT min(COALESCE(p.checked_at, p.created_at)) FROM payments p
                WHERE p.bill_id = b.id AND p.status = 'confirmed') AS paid_at
        FROM bills b JOIN bill_payment_status ps ON ps.bill_id = b.id LEFT JOIN customers c ON c.id = b.customer_id
        WHERE b.shop_id = :s AND b.order_id = ANY(:ids) ORDER BY b.id""", ids=ids)
    return {
        "orders": orders,
        "bills": bills,
        "lines": rows("SELECT bill_id, line_no, product_id, description, quantity FROM bill_items "
                      "WHERE shop_id = :s AND bill_id = ANY(:ids) ORDER BY bill_id, line_no", ids=[b["id"] for b in bills]),
        "customers": rows("SELECT id, name, business_name, area FROM customers WHERE shop_id = :s AND is_active"),
        "products": rows("""
            SELECT p.id, p.display_name, p.model, p.variant, b.name AS brand, c.name AS category,
                   COALESCE((SELECT array_agg(a.alias) FROM product_aliases a WHERE a.product_id = p.id), '{}') AS aliases
            FROM products p JOIN categories c ON c.id = p.category_id LEFT JOIN brands b ON b.id = p.brand_id
            WHERE p.shop_id = :s AND p.is_active"""),
        "people": rows("""
            SELECT phone, name, 'Customer' AS kind FROM customers WHERE shop_id = :s AND phone IS NOT NULL
            UNION ALL SELECT phone, name, 'Shopkeeper' FROM users WHERE shop_id = :s"""),
        "messages": rows(f"SELECT direction, counterpart_phone, message_type, status, is_billable, cost_pkr FROM message_log "
                         f"WHERE shop_id = :s AND created_at {between}"),
    }


# ------------------------------------------------------------------------------- measuring
def _share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.0%})" if whole else "none yet"


def _minutes(pairs) -> dict | None:
    times = [(b - a).total_seconds() / 60 for a, b in pairs if a and b and b >= a]
    return {"count": len(times), "middle": median(times), "fastest": min(times), "slowest": max(times)} if times else None


def _charged(m: dict) -> bool:
    return bool(m["is_billable"]) and m["status"] in ("delivered", "read")


def contact_costs(data: dict) -> list[dict]:
    """One row for each phone we sent a message to, the most expensive first. Labels hold no names."""
    people = {p["phone"]: p for p in data["people"]}           # the shopkeeper's own number wins over a customer's
    rows = {}
    for m in data["messages"]:
        if m["direction"] != "out":
            continue
        phone = m["counterpart_phone"]
        r = rows.setdefault(phone, {"phone": phone, "sent": 0, "charged": 0, "cost": 0.0})
        r["sent"] += 1
        r["charged"] += _charged(m)
        r["cost"] += float(m["cost_pkr"] or 0)
    count = Counter()
    ranked = sorted(rows.values(), key=lambda r: (-r["cost"], -r["sent"], r["phone"]))
    for r in ranked:
        person = people.get(r["phone"], {"name": "", "kind": "Unknown number"})
        count[person["kind"]] += 1
        r["name"], r["contact"] = person["name"], f"{person['kind']} {count[person['kind']]}"
    return ranked


def measure(data: dict) -> dict:
    """The numbers of the report. data: what load() returns."""
    orders = {o["id"]: o for o in data["orders"]}
    confirmed = [b for b in data["bills"] if b["status"] == "confirmed" and b["order_id"] in orders]
    on_bill = {}
    for line in data["lines"]:
        on_bill.setdefault(line["bill_id"], []).append(line["product_id"])
    products = [Product.from_row(p) for p in data["products"]]

    items = {"text": Counter(), "voice": Counter()}
    customers = Counter()
    for b in confirmed:
        o = orders[b["order_id"]]
        kind = "voice" if o["source"] == "whatsapp_voice" else "text"
        final = Counter(on_bill.get(b["id"], []))
        for raw in (o["parsed"] or {}).get("items", []):
            got = match_item(OrderItem.model_validate(raw), products).matched
            if got.product_id is None or got.needs_review:
                items[kind]["asked"] += 1
            elif final[got.product_id] > 0:
                final[got.product_id] -= 1
                items[kind]["right"] += 1
            else:
                items[kind]["wrong"] += 1
        if b["customer_id"] is None:
            continue
        if not o["customer_name_typed"]:
            customers["name not saved"] += 1
            continue
        r = find_customer(o["customer_name_typed"], data["customers"])
        customers["asked" if r.status != "found" else "right" if r.customer_id == b["customer_id"] else "wrong"] += 1

    received = [m for m in data["messages"] if m["direction"] == "in"]
    sent = [m for m in data["messages"] if m["direction"] == "out"]
    cost = float(sum(m["cost_pkr"] or 0 for m in sent))
    created = {b["id"]: orders[b["order_id"]]["created_at"] for b in confirmed}
    return {
        "orders": len(orders),
        "bills": len({b["order_id"] for b in data["bills"]}),
        "confirmed": len(confirmed),
        "not confirmed": Counter(b["status"] for b in data["bills"] if b["status"] != "confirmed"),
        "paid": sum(b["payment_status"] == "paid" for b in confirmed),
        "delivered": sum(b["delivered_at"] is not None for b in confirmed),
        "changed": sum(b["change_count"] > 0 for b in confirmed),
        "items": items,
        "customers": customers,
        "voice orders": sum(o["source"] == "whatsapp_voice" for o in orders.values()),
        "voice notes": sum(m["message_type"] == "audio" for m in received),
        "to confirm": _minutes((created[b["id"]], b["confirmed_at"]) for b in confirmed),
        "to payment": _minutes((created[b["id"]], b["paid_at"]) for b in confirmed),
        "messages sent": len(sent),
        "messages charged": sum(_charged(m) for m in sent),
        "messages failed": sum(m["status"] == "failed" for m in sent),
        "cost": cost,
        "cost per bill": cost / len(confirmed) if confirmed else None,
        "contacts": contact_costs(data),
    }


# ------------------------------------------------------------------------------- the sheet to check by hand
def _cell(value):
    """A cell starting with = + - @ would run as a formula in Excel."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@") and value != "-" else value


def write_contacts(contacts: list[dict], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CONTACT_FIELDS)
        for r in contacts:
            w.writerow([_cell(c) for c in (r["contact"], r["name"], r["phone"], r["sent"], r["charged"], round(r["cost"], 2))])
    return len(contacts)


def write_sheet(data: dict, path: Path) -> int:
    orders = {o["id"]: o for o in data["orders"]}
    bills = {b["id"]: b for b in data["bills"] if b["status"] == "confirmed" and b["order_id"] in orders}
    path.parent.mkdir(parents=True, exist_ok=True)
    count, seen = 0, set()
    with open(path, "x", newline="", encoding="utf-8-sig") as f:      # "x": never over a sheet already filled in
        w = csv.DictWriter(f, SHEET_FIELDS)
        w.writeheader()
        for line in data["lines"]:
            b = bills.get(line["bill_id"])
            if b is None:
                continue
            o = orders[b["order_id"]]
            first = b["id"] not in seen                                 # the customer is marked once per bill
            seen.add(b["id"])
            row = [o["id"], o["source"], o["order_text"], o["customer_name_typed"] or "", b["customer"] or "",
                   line["description"], line["quantity"], "" if first else "-", ""]
            w.writerow(dict(zip(SHEET_FIELDS, map(_cell, row))))
            count += 1
    return count


def read_sheet(path: Path) -> dict:
    """{"items": (yes, checked), "customers": (yes, checked)} from the yes/no columns. Empty cells do not count."""
    found = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for name, column in (("items", "item right"), ("customers", "customer right")):
        marks = [(r[column] or "").strip().lower() for r in rows]
        yes, no = sum(m in ("yes", "y", "haan") for m in marks), sum(m in ("no", "n", "nahi") for m in marks)
        found[name] = (yes, yes + no)
    return found


# ------------------------------------------------------------------------------- the report
def report(m: dict, shop: str, start: date, end: date, checked: dict | None = None, meta_bill: float | None = None) -> str:
    def matched(c: Counter) -> str:
        sure = c["right"] + c["wrong"]
        return f"{_share(c['right'], sure)}, asked the shopkeeper {c['asked']} times" if sure or c["asked"] else "none yet"

    def time(t: dict | None) -> str:
        return (f"{t['middle']:.0f} min in the middle, {t['fastest']:.0f} to {t['slowest']:.0f} min ({t['count']} bills)"
                if t else "none yet")

    both = m["items"]["text"] + m["items"]["voice"]
    lines = [
        f"# Trial results: {shop}", "", f"{start:%d %b %Y} to {end:%d %b %Y}", "", "| Measure | Result |", "|---|---|",
        f"| Orders received | {m['orders']} |",
        f"| Orders that became a bill | {_share(m['bills'], m['orders'])} |",
        f"| Bills confirmed by the customer | {m['confirmed']} |",
        *(f"| Bills {status} | {n} |" for status, n in sorted(m["not confirmed"].items())),
        f"| Confirmed bills fully paid | {_share(m['paid'], m['confirmed'])} |",
        f"| Confirmed bills delivered | {_share(m['delivered'], m['confirmed'])} |",
        f"| Bills the customer changed first | {_share(m['changed'], m['confirmed'])} |",
        f"| Items matched right | {matched(both)} |",
        f"| - typed orders | {matched(m['items']['text'])} |",
        f"| - voice orders | {matched(m['items']['voice'])} |",
        f"| Customers matched right | {matched(m['customers'])} |",
        f"| Voice orders | {_share(m['voice orders'], m['orders'])} |",
        f"| Voice notes received (orders, names and commands) | {m['voice notes']} |",
        f"| Order to confirm | {time(m['to confirm'])} |",
        f"| Order to first payment | {time(m['to payment'])} |",
        f"| Messages sent / charged / failed | {m['messages sent']} / {m['messages charged']} / {m['messages failed']} |",
        f"| Message cost | Rs {m['cost']:,.2f} |",
        "| Message cost per confirmed bill | " + (f"Rs {m['cost per bill']:,.2f} |" if m["cost per bill"] is not None else "none yet |"),
    ]
    if checked:
        lines += [f"| Items right, checked by hand | {_share(*checked['items'])} |",
                  f"| Customers right, checked by hand | {_share(*checked['customers'])} |"]
    if meta_bill is not None:
        lines.append(f"| Meta's billing page | Rs {meta_bill:,.2f} (our count differs by Rs {m['cost'] - meta_bill:+,.2f}) |")
    if m["customers"]["name not saved"]:
        lines += ["", f"The typed customer name was not saved for {m['customers']['name not saved']} bills, "
                      "so those are not in \"Customers matched right\"."]
    if m["contacts"]:
        lines += ["", "## Message cost per contact", "", "| Contact | Sent | Charged | Cost | Share |", "|---|---|---|---|---|"]
        shown, rest = m["contacts"][:MOST_CONTACTS], m["contacts"][MOST_CONTACTS:]
        if rest:
            shown = [*shown, {"contact": f"{len(rest)} others", **{k: sum(r[k] for r in rest) for k in ("sent", "charged", "cost")}}]
        lines += [f"| {r['contact']} | {r['sent']} | {r['charged']} | Rs {r['cost']:,.2f} | "
                  f"{r['cost'] / m['cost'] if m['cost'] else 0:.0%} |" for r in shown]
    lines += ["", "\"Right\" means the same product or customer as on the bill the customer confirmed. "
                  "Message cost is WhatsApp only: Gemini, Groq and the server are not in it."]
    return "\n".join(lines) + "\n"


def main() -> None:
    from ai.eval_parser import load_env_file
    ap = argparse.ArgumentParser(description="Trial results from the database (read only).")
    ap.add_argument("--shop", required=True, help="the shop's exact name")
    ap.add_argument("--from", dest="start", type=date.fromisoformat, required=True, help="first day, 2026-12-30")
    ap.add_argument("--to", dest="end", type=date.fromisoformat, required=True, help="last day, included")
    ap.add_argument("--sheet", type=Path, help="write a sheet to mark yes/no by hand")
    ap.add_argument("--checked", type=Path, help="read a sheet that was marked by hand")
    ap.add_argument("--contacts", type=Path, help="write the name and phone behind each contact of the report")
    ap.add_argument("--meta-bill", type=float, help="total of Meta's billing page for these days, in rupees")
    ap.add_argument("--out", type=Path, help="also save the report to this file")
    args = ap.parse_args()
    if args.end < args.start:
        ap.error("--to is before --from")
    load_env_file()
    if not os.environ.get("DATABASE_URL"):
        raise SystemExit("DATABASE_URL is not set")
    from sqlalchemy import text

    from backend.app.db import engine
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        data = load(conn, args.shop, args.start, args.end)
        conn.rollback()
    m = measure(data)
    words = report(m, args.shop, args.start, args.end,
                   read_sheet(args.checked) if args.checked else None, args.meta_bill)
    sys.stdout.reconfigure(encoding="utf-8")
    print(words)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(words, encoding="utf-8")
    for path, write, what in ((args.sheet, write_sheet, data), (args.contacts, write_contacts, m["contacts"])):
        if path is None:
            continue
        try:
            print(f"{write(what, path)} lines written to {path}")
        except FileExistsError:
            raise SystemExit(f"{path} is already there; choose another name so nothing is lost.")


if __name__ == "__main__":
    main()
