"""
bot/set_pin.py - set a shop's WhatsApp PIN. The owner's own number needs no PIN; the PIN links OTHER phones
(a munshi, or a team member testing a demo shop) to the shop.

    py -m bot.set_pin --shop "ABC Traders (DEMO)"        (from the repo root, with DATABASE_URL and JWT_SECRET in .env)

Setting a new PIN also unlinks every phone that used the old one. The PIN is never shown or saved as plain text.
"""
import argparse
import getpass
import re

from dotenv import load_dotenv
from sqlalchemy import text


def set_pin(conn, shop: str, pin: str) -> None:
    from backend.app.security import hash_password, verify_password
    if not re.fullmatch(r"[0-9]{4,8}", pin):
        raise SystemExit("The PIN must be 4 to 8 digits")
    row = conn.execute(text("SELECT id FROM shops WHERE name = :n AND is_active"), {"n": shop}).first()
    if row is None:
        raise SystemExit("No active shop has exactly this name")
    others = conn.execute(text("SELECT whatsapp_pin_hash FROM shops WHERE id <> :s AND whatsapp_pin_hash IS NOT NULL"),
                          {"s": row.id}).scalars()
    if any(verify_password(pin, h) for h in others):
        raise SystemExit("Choose another PIN")              # a PIN must point to exactly one shop
    conn.execute(text("UPDATE shops SET whatsapp_pin_hash = :h WHERE id = :s"), {"h": hash_password(pin), "s": row.id})
    conn.execute(text("DELETE FROM bot_sessions WHERE shop_id = :s AND role = 'shopkeeper'"), {"s": row.id})


def main() -> None:
    ap = argparse.ArgumentParser(description="Set a shop's WhatsApp PIN")
    ap.add_argument("--shop", required=True, help="the shop's exact name")
    args = ap.parse_args()
    load_dotenv()
    from backend.app.db import engine
    pin = getpass.getpass("New PIN (4 to 8 digits, not shown): ")
    if getpass.getpass("Again: ") != pin:
        raise SystemExit("The two PINs are not the same")
    with engine.begin() as conn:
        set_pin(conn, args.shop, pin)
    print("Done. Send this PIN to the bot from the phone you want to link.")


if __name__ == "__main__":
    main()
