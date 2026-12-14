"""Delete ONE shop and everything that belongs to it  (WBS Week 5: Backend fixes, "a delete-shop script").

When is this used? A trial shop that leaves and asks for its data to be removed, or an old test shop.
It is permanent: there is no undo. So it is careful:

  python -m app.delete_shop --list                      list the shops (id, name, demo or real, bills)
  python -m app.delete_shop --shop-id 7                 DRY RUN: shows what would be deleted, deletes nothing
  python -m app.delete_shop --shop-id 7 --confirm "Exact Shop Name"
                                                        deletes, only if the name is typed EXACTLY

Run it from inside backend/. It uses DATABASE_URL from your .env, so check which database that is first.
Everything is deleted in ONE transaction: if anything goes wrong, nothing is deleted.
Shared lists (categories, brands, warranty rules, WhatsApp prices) and other shops are never touched.
The history protection of 0001 stays on for everyone else (migration 0004 makes the one exception).
"""
import argparse
import sys

from sqlalchemy import text

from .db import engine

# Children first, so no row is left pointing at a deleted row.
SHOP_TABLES = [
    "bot_sessions", "bill_item_serials", "stock_movements", "khata_entries", "payments", "bill_items", "bills",
    "orders", "message_log", "product_price_history", "product_aliases", "purchase_items", "purchases",
    "suppliers", "whatsapp_consents", "customers", "products", "audit_logs", "users",
]


def list_shops(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(text("""
        SELECT s.id, s.name, s.is_demo, CAST(s.created_at AS date) AS created,
               (SELECT count(*) FROM bills b WHERE b.shop_id = s.id) AS bills
        FROM shops s ORDER BY s.id""")).mappings().all()]


def count_rows(conn, shop_id: int) -> dict[str, int]:
    counts = {t: conn.execute(text(f"SELECT count(*) FROM {t} WHERE shop_id = :id"), {"id": shop_id}).scalar_one()
              for t in SHOP_TABLES}
    counts["shops"] = conn.execute(text("SELECT count(*) FROM shops WHERE id = :id"), {"id": shop_id}).scalar_one()
    return counts


def delete_shop(conn, shop_id: int, confirm_name: str) -> dict[str, int]:
    """Delete the shop inside the caller's transaction. Raises ValueError (and deletes nothing) if unsure."""
    shop = conn.execute(text("SELECT id, name FROM shops WHERE id = :id FOR UPDATE"), {"id": shop_id}).mappings().first()
    if shop is None:
        raise ValueError(f"No shop with id {shop_id}")
    if confirm_name != shop["name"]:
        raise ValueError(f'The name does not match. To delete, type exactly: --confirm "{shop["name"]}"')

    before = count_rows(conn, shop_id)
    # The one allowed exception to "history is never deleted", for THIS transaction and THIS shop only.
    conn.execute(text("SELECT set_config('shoppilot.deleting_shop', :id, true)"), {"id": str(shop_id)})
    conn.execute(text("UPDATE message_log SET bill_id = NULL WHERE shop_id = :id"), {"id": shop_id})
    conn.execute(text("""DELETE FROM audit_logs WHERE shop_id IS NULL
                         AND user_id IN (SELECT id FROM users WHERE shop_id = :id)"""), {"id": shop_id})
    for t in SHOP_TABLES:
        conn.execute(text(f"DELETE FROM {t} WHERE shop_id = :id"), {"id": shop_id})
    conn.execute(text("DELETE FROM shops WHERE id = :id"), {"id": shop_id})
    conn.execute(text("SELECT set_config('shoppilot.deleting_shop', '', true)"))

    left = {t: n for t, n in count_rows(conn, shop_id).items() if n}
    if left:
        raise RuntimeError(f"Something was left behind {left}; nothing is deleted")   # caller rolls back
    return before


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.delete_shop", description="Delete one shop and all its data.")
    ap.add_argument("--list", action="store_true", help="list the shops")
    ap.add_argument("--shop-id", type=int)
    ap.add_argument("--confirm", help="the shop's exact name; without it nothing is deleted (dry run)")
    a = ap.parse_args(argv[1:])

    if a.list or a.shop_id is None:
        with engine.connect() as conn:
            for s in list_shops(conn):
                kind = "demo" if s["is_demo"] else "REAL"
                print(f"  id {s['id']:>4}  {kind:<4}  bills {s['bills']:>5}  since {s['created']}  {s['name']}")
        if a.shop_id is None and not a.list:
            print("\nChoose one with --shop-id <id>")
        return 0

    if a.confirm is None:                                   # dry run
        with engine.connect() as conn:
            shop = conn.execute(text("SELECT name, is_demo FROM shops WHERE id = :id"), {"id": a.shop_id}).mappings().first()
            if shop is None:
                print(f"No shop with id {a.shop_id}")
                return 1
            counts = count_rows(conn, a.shop_id)
        print(f'DRY RUN - nothing deleted. Shop {a.shop_id}: "{shop["name"]}" ({"demo" if shop["is_demo"] else "REAL shop"})')
        for t, n in counts.items():
            if n:
                print(f"  {t:<22} {n:>7} rows")
        print(f'\nTo delete it for ever:  python -m app.delete_shop --shop-id {a.shop_id} --confirm "{shop["name"]}"')
        return 0

    try:
        with engine.begin() as conn:
            deleted = delete_shop(conn, a.shop_id, a.confirm)
    except (ValueError, RuntimeError) as e:
        print("NOT DELETED: " + str(e))
        return 1
    print(f'Deleted shop {a.shop_id} "{a.confirm}" and {sum(deleted.values())} rows:')
    for t, n in deleted.items():
        if n:
            print(f"  {t:<22} {n:>7}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
