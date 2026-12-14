"""
counter/usage.py - the message counter.
Owner: Abdul Hannan (WBS task "Message counter", Week 3).

"Count every billed message and its cost for each shop, so the team sees the real cost per bill.
 Warn when the monthly budget is near."

Where the numbers come from (Ali's database, design v1.3):
- message_log            one row per WhatsApp message, in or out. Meta's status webhook says if a sent
                         message is charged (pricing type "regular") and its category (utility, ...).
- whatsapp_rates         Meta's price per category in US dollars, and our dollar-to-rupee rate.
                         No price is typed in this code: a new Meta price is a new row in that table.
- message_usage_monthly  the view that adds it up per shop and month (Pakistan time).

A message costs money only when Meta says "regular" AND it was delivered (cost_pkr in message_log).

Use from the bot (Sarab), with a database connection from the backend:
    from backend.app.db import engine
    from counter.usage import log_outgoing, record_status, budget_check

    with engine.begin() as conn:
        if budget_check(conn, shop_id)["state"] == "reached":
            ...send the invoice to the shopkeeper instead (bot message BUDGET_REACHED)
        log_outgoing(conn, shop_id=shop_id, wa_message_id=wamid, to_phone=phone,
                     message_type="template", template_name="invoice_pdf", bill_id=bill_id)

    # for every item in value["statuses"] of Meta's webhook:
    with engine.begin() as conn:
        result = record_status(conn, status)
    if result["warn"]:                       # "BUDGET_NEAR" or "BUDGET_REACHED", once per crossing
        send_text(shopkeeper_phone, result["text"])

The dashboard reads it at GET /api/v1/messages/usage (counter/api.py).
"""
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import text

from bot.messages import SETTINGS, msg, rs

PKT = ZoneInfo("Asia/Karachi")
WARN_PERCENT = SETTINGS["BUDGET_WARN_PERCENT"]          # 80: the team changes it in bot/messages.py

# A status only moves forward: sent -> delivered -> read. "failed" replaces "sent" only.
STATUS_RANK = {"received": 0, "sent": 1, "failed": 2, "delivered": 3, "read": 4}
NAME = re.compile(r"^[a-z_]+$")                         # what the database accepts for Meta's words

# The month as Pakistan time: [start, start of next month)
MONTH_RANGE = """created_at >= (CAST(:month AS date)::timestamp AT TIME ZONE 'Asia/Karachi')
             AND created_at <  ((CAST(:month AS date) + interval '1 month') AT TIME ZONE 'Asia/Karachi')"""


# ----------------------------------------------------------------------------------- months
def this_month() -> date:
    return datetime.now(PKT).date().replace(day=1)


def parse_month(value: str | None) -> date:
    """'2026-12' -> date(2026, 12, 1). None -> this month in Pakistan."""
    if not value:
        return this_month()
    m = re.fullmatch(r"(\d{4})-(\d{2})", value)
    if not m or not 1 <= int(m.group(2)) <= 12:
        raise ValueError("month must look like 2026-12")
    return date(int(m.group(1)), int(m.group(2)), 1)


def _num(x) -> float:
    return round(float(x or 0), 2)


# ----------------------------------------------------------------------------------- budget
def budget_state(spent: float, budget: float | None) -> str:
    """no_budget / ok / near (WARN_PERCENT or more) / reached (100% or more)."""
    if budget is None:
        return "no_budget"
    if spent >= budget:
        return "reached"
    if spent >= budget * WARN_PERCENT / 100:
        return "near"
    return "ok"


def _spent(conn, shop_id: int, month: date) -> float:
    return _num(conn.execute(text(
        "SELECT cost_pkr FROM message_usage_monthly WHERE shop_id = :s AND month = :m"),
        {"s": shop_id, "m": month}).scalar())


def _budget(conn, shop_id: int) -> float | None:
    b = conn.execute(text("SELECT monthly_message_budget_pkr FROM shops WHERE id = :s"), {"s": shop_id}).scalar()
    return None if b is None else float(b)


def budget_check(conn, shop_id: int, month: date | None = None) -> dict:
    """Before sending a billed message: is the shop's WhatsApp budget for this month used up?"""
    month = month or this_month()
    spent, budget = _spent(conn, shop_id, month), _budget(conn, shop_id)
    return {"spent_pkr": spent, "budget_pkr": budget, "state": budget_state(spent, budget),
            "used_pct": round(spent * 100 / budget, 1) if budget else None}


# ----------------------------------------------------------------------------------- writing
def log_outgoing(conn, *, shop_id: int | None, wa_message_id: str, to_phone: str, message_type: str,
                 template_name: str | None = None, bill_id: int | None = None) -> bool:
    """Save a message we just sent (wa_message_id = the id in Meta's answer). False if it was saved before."""
    row = conn.execute(text("""
        INSERT INTO message_log (shop_id, direction, wa_message_id, counterpart_phone, message_type,
                                 template_name, bill_id, status)
        VALUES (:shop, 'out', :wa, :phone, :type, :tpl, :bill, 'sent')
        ON CONFLICT (wa_message_id) DO NOTHING RETURNING id"""),
        {"shop": shop_id, "wa": wa_message_id, "phone": to_phone, "type": message_type,
         "tpl": template_name, "bill": bill_id}).first()
    return row is not None


def _pricing(status: dict) -> tuple[str | None, str | None]:
    """Meta's 'pricing' part: type regular = charged; free_customer_service / free_entry_point = free.
    Old webhooks have no type, only billable true/false."""
    p = status.get("pricing") or {}
    ptype = (p.get("type") or "").lower() or None
    if ptype is None and "billable" in p:
        ptype = "regular" if p["billable"] is True else "free_customer_service"
    cat = (p.get("category") or "").lower() or None
    return (ptype if ptype and NAME.match(ptype) else None,
            cat if cat and NAME.match(cat) else None)


def record_status(conn, status: dict) -> dict:
    """Save one item of 'statuses' from Meta's webhook: the new status and the price.

    Returns {"found", "shop_id", "status", "cost_pkr", "warn", "text"}. "warn" is "BUDGET_NEAR" or
    "BUDGET_REACHED" only for the message that crosses the line, so each warning is sent once.
    Meta may send the same status twice or out of order; that never counts a message twice.
    """
    none = {"found": False, "shop_id": None, "status": None, "cost_pkr": 0.0, "warn": None, "text": None}
    wa_id, new = status.get("id"), status.get("status")
    if not wa_id or new not in STATUS_RANK:
        return none
    shop_id = conn.execute(text("SELECT shop_id FROM message_log WHERE wa_message_id = :w"), {"w": wa_id}).scalar()
    if shop_id is not None:
        # One shop at a time, so two webhooks at the same moment cannot both (or neither) send the warning.
        conn.execute(text("SELECT id FROM shops WHERE id = :s FOR UPDATE"), {"s": shop_id})
    row = conn.execute(text("""
        SELECT id, shop_id, status, cost_pkr, created_at FROM message_log
        WHERE wa_message_id = :w FOR UPDATE"""), {"w": wa_id}).mappings().first()
    if row is None:                                    # not one of ours (or not saved): nothing to count
        return none

    ptype, pcat = _pricing(status)
    next_status = new if STATUS_RANK[new] > STATUS_RANK.get(row["status"], 0) else row["status"]
    after = conn.execute(text("""
        UPDATE message_log
        SET status = :st,
            pricing_type = COALESCE(pricing_type, :pt),
            pricing_category = COALESCE(pricing_category, :pc)
        WHERE id = :id RETURNING cost_pkr"""),
        {"st": next_status, "pt": ptype, "pc": pcat, "id": row["id"]}).scalar_one()
    added = _num(after) - _num(row["cost_pkr"])
    result = {"found": True, "shop_id": row["shop_id"], "status": next_status, "cost_pkr": _num(after),
              "warn": None, "text": None}

    if added > 0 and row["shop_id"] is not None:
        budget = _budget(conn, row["shop_id"])
        if budget is not None:
            month = row["created_at"].astimezone(PKT).date().replace(day=1)
            spent = _spent(conn, row["shop_id"], month)
            before = budget_state(spent - added, budget)
            now = budget_state(spent, budget)
            if now != before and now in ("near", "reached"):
                result["warn"] = "BUDGET_NEAR" if now == "near" else "BUDGET_REACHED"
                result["text"] = (msg("BUDGET_NEAR", spent=rs(spent), budget=rs(budget)) if now == "near"
                                  else msg("BUDGET_REACHED", budget=rs(budget)))
    return result


# ----------------------------------------------------------------------------------- reading
def rates_for_month(conn, month: date) -> list[dict]:
    """The Meta prices that apply in this month: the one in force on the 1st, plus any that start later in it."""
    rows = conn.execute(text("""
        SELECT category, valid_from, price_usd, usd_to_pkr FROM whatsapp_rates
        WHERE valid_from < CAST(:m AS date) + interval '1 month'
        ORDER BY category, valid_from"""), {"m": month}).mappings().all()
    out = []
    for cat in sorted({r["category"] for r in rows}):
        mine = [r for r in rows if r["category"] == cat]
        start = [r for r in mine if r["valid_from"] <= month][-1:]          # in force on the 1st
        out += start + [r for r in mine if r["valid_from"] > month]          # changes during the month
    return [{"category": r["category"], "valid_from": r["valid_from"].isoformat(),
             "price_usd": float(r["price_usd"]), "usd_to_pkr": float(r["usd_to_pkr"]),
             "price_pkr": round(float(r["price_usd"]) * float(r["usd_to_pkr"]), 2)} for r in out]


def month_usage(conn, shop_id: int, month: date) -> dict:
    """Everything the dashboard shows about one shop's WhatsApp messages in one month."""
    p = {"s": shop_id, "month": month}
    v = conn.execute(text("""
        SELECT messages_in, messages_out, billable_delivered, billable_without_rate, cost_pkr
        FROM message_usage_monthly WHERE shop_id = :s AND month = :month"""), p).mappings().first() or {}
    by_cat = conn.execute(text(f"""
        SELECT pricing_category AS category, count(*) AS n, COALESCE(sum(cost_pkr), 0) AS cost
        FROM message_log
        WHERE shop_id = :s AND is_billable AND status IN ('delivered', 'read') AND {MONTH_RANGE}
        GROUP BY pricing_category ORDER BY pricing_category"""), p).mappings().all()
    confirmed = conn.execute(text(f"""
        SELECT count(*) FROM bills WHERE shop_id = :s AND confirmed_at IS NOT NULL
          AND {MONTH_RANGE.replace('created_at', 'confirmed_at')}"""), p).scalar_one()
    # The real cost of a bill: what its own messages cost (invoice, payment check, ...).
    per_bill = conn.execute(text(f"""
        SELECT count(*) AS bills, COALESCE(avg(cost), 0) AS avg_cost FROM (
            SELECT bill_id, sum(cost_pkr) AS cost FROM message_log
            WHERE shop_id = :s AND bill_id IS NOT NULL AND {MONTH_RANGE}
            GROUP BY bill_id) b"""), p).mappings().one()

    cost = _num(v.get("cost_pkr"))
    budget = _budget(conn, shop_id)
    return {
        "month": month.strftime("%Y-%m"),
        "messages_in": int(v.get("messages_in") or 0),
        "messages_out": int(v.get("messages_out") or 0),
        "billable_delivered": int(v.get("billable_delivered") or 0),
        "billable_without_rate": int(v.get("billable_without_rate") or 0),
        "by_category": {(r["category"] or "unknown"): {"count": int(r["n"]), "cost_pkr": _num(r["cost"])}
                        for r in by_cat},
        "cost_pkr": cost,
        "budget_pkr": budget,
        "budget_used_pct": round(cost * 100 / budget, 1) if budget else None,
        "budget_state": budget_state(cost, budget),
        "budget_warn_pct": WARN_PERCENT,
        "confirmed_bills": int(confirmed),
        "cost_per_confirmed_bill_pkr": round(cost / confirmed, 2) if confirmed else None,
        "bills_with_messages": int(per_bill["bills"]),
        "message_cost_per_bill_pkr": _num(per_bill["avg_cost"]) if per_bill["bills"] else None,
        "rates_used": rates_for_month(conn, month),
    }


def all_shops_usage(conn, month: date) -> dict:
    """The team's view (finance): every shop's cost in one month, and the totals. Not for shopkeepers."""
    shops = conn.execute(text("SELECT id, name, is_demo FROM shops ORDER BY id")).mappings().all()
    rows = []
    for s in shops:
        u = month_usage(conn, s["id"], month)
        if u["messages_in"] or u["messages_out"] or u["confirmed_bills"]:
            rows.append({"shop_id": s["id"], "name": s["name"], "is_demo": s["is_demo"],
                         **{k: u[k] for k in ("messages_in", "messages_out", "billable_delivered",
                                              "billable_without_rate", "cost_pkr", "budget_pkr", "budget_state",
                                              "confirmed_bills", "cost_per_confirmed_bill_pkr",
                                              "message_cost_per_bill_pkr")}})
    unmatched = conn.execute(text(f"""
        SELECT count(*) AS n, COALESCE(sum(cost_pkr), 0) AS cost FROM message_log
        WHERE shop_id IS NULL AND {MONTH_RANGE}"""), {"month": month}).mappings().one()
    cost = round(sum(r["cost_pkr"] for r in rows) + _num(unmatched["cost"]), 2)
    bills = sum(r["confirmed_bills"] for r in rows)
    return {"month": month.strftime("%Y-%m"), "shops": rows,
            "no_shop": {"messages": int(unmatched["n"]), "cost_pkr": _num(unmatched["cost"])},
            "total": {"cost_pkr": cost, "confirmed_bills": bills,
                      "cost_per_confirmed_bill_pkr": round(cost / bills, 2) if bills else None,
                      "billable_without_rate": sum(r["billable_without_rate"] for r in rows)},
            "rates_used": rates_for_month(conn, month)}
