"""ONE command resets a clean demo shop  (WBS Week 6: Demo and release, Ali; critical step 12).

    python -m app.reset_demo                  asks you to type RESET, then resets
    python -m app.reset_demo --yes            no question (for scripts and the timer)
    python -m app.reset_demo --yes --catalogue ..\\docs\\catalogue\\electronics_catalogue.csv
    python -m app.reset_demo --yes --no-bills    clean shops with no bills at all

Run it from inside backend/. It uses DATABASE_URL from your .env: check which database that is.
On the test server it can also be started by the timer workflow ("reset-demo", see docs/RUNBOOK.md).

What it does, in ONE transaction (all of it, or nothing; if anything fails the old demo stays as it was):
  1. deletes every DEMO shop (shops.is_demo = true) with all its data, using the delete-shop script (Week 5)
  2. loads the demo shops again: ABC Traders (DEMO) and XYZ Electronics (DEMO), products, customers, logins
  3. makes the 3 demo bills through the real billing code (Bilal confirmed + paid + delivered,
     Usman sent and waiting, Sana draft with one flagged line), unless --no-bills
REAL shops (is_demo = false) are never touched. Bill numbers start again at 1 in the demo shops.
Do it on the morning of the demo: Usman's invoice expires 24 hours after the reset.
Who waits for this: Shahwaiz (Demo view: a fixed click path) and Abbas (Demo video) - same data every time.
"""
import argparse
import sys

from sqlalchemy import text

from . import delete_shop, demo_bills, seed_demo
from .db import engine

LOCK = 6_062_026          # one reset at a time (a PostgreSQL advisory lock number, any fixed number works)


def reset(conn, catalogue=None, with_bills: bool = True) -> dict:
    """Reset inside the caller's transaction. Returns what was removed and what was made."""
    conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": LOCK})
    real_before = conn.execute(text("SELECT count(*) FROM shops WHERE NOT is_demo")).scalar_one()
    removed = {}
    for shop_id, name in conn.execute(text("SELECT id, name FROM shops WHERE is_demo ORDER BY id")).all():
        removed[name] = sum(delete_shop.delete_shop(conn, shop_id, name).values())

    seed_demo.load_demo(conn, catalogue)
    made = demo_bills.make_demo_bills(conn) if with_bills else None

    shops = [dict(r) for r in conn.execute(text("""
        SELECT s.name, (SELECT count(*) FROM products p WHERE p.shop_id = s.id) AS products,
               (SELECT count(*) FROM customers c WHERE c.shop_id = s.id) AS customers,
               (SELECT count(*) FROM bills b WHERE b.shop_id = s.id) AS bills
        FROM shops s WHERE s.is_demo ORDER BY s.id""")).mappings().all()]
    if conn.execute(text("SELECT count(*) FROM shops WHERE NOT is_demo")).scalar_one() != real_before:
        raise RuntimeError("A real shop changed during the reset; nothing is changed")   # caller rolls back
    return {"removed_rows": removed, "demo_shops": shops, "demo_bills": made}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.reset_demo", description="Reset the demo shops to a clean start.")
    ap.add_argument("--yes", action="store_true", help="do not ask; reset at once")
    ap.add_argument("--catalogue", help="also load this products CSV into both demo shops (e.g. Abbas's catalogue)")
    ap.add_argument("--no-bills", action="store_true", help="leave the demo shops with no bills")
    a = ap.parse_args(argv[1:])

    with engine.connect() as conn:
        db = conn.execute(text("SELECT current_database()")).scalar_one()
        real = conn.execute(text("SELECT count(*) FROM shops WHERE NOT is_demo")).scalar_one()
    print(f'Database "{db}": the DEMO shops will be deleted and made again. {real} real shop(s) will not be touched.')
    if not a.yes and input("Type RESET to continue: ").strip() != "RESET":
        print("Not reset. Nothing changed.")
        return 1

    try:
        with engine.begin() as conn:
            result = reset(conn, a.catalogue, with_bills=not a.no_bills)
    except Exception as e:                                  # the transaction is rolled back: old demo stays
        print(f"NOT RESET ({type(e).__name__}: {e}). Nothing changed.")
        return 1

    for name, n in result["removed_rows"].items():
        print(f"  removed old {name}: {n} rows")
    for s in result["demo_shops"]:
        print(f"  {s['name']}: {s['products']} products, {s['customers']} customers, {s['bills']} bills")
    if result["demo_bills"]:
        demo_bills.print_story(result["demo_bills"])
    seed_demo.print_logins()
    print("\nThe demo is clean. Check: open /health, then log in with a demo login.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
