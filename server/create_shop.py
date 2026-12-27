"""Make a real shop and its owner's login on the production database (WBS Week 5, "Production launch").

Until the dashboard has a sign-up page, this is how a pilot shop gets an account. It is careful:

    py -m server.create_shop --name "Shop Name" --city Lahore --owner-name "Owner" --owner-phone +923001234567
        DRY RUN: checks everything and shows what would be made. Changes nothing.
    py -m server.create_shop ... --confirm
        Makes the shop and the login, in ONE transaction.

- It asks for the owner's password (and, if you add --pin, the shop PIN for the shared WhatsApp number)
  without showing it. Passwords are never typed on the command line, so they are not saved in the history.
  Only bcrypt hashes are stored, the same way the backend's login checks them.
- It uses DATABASE_URL. It refuses the test server's database (called just "shoppilot"): real shops only go
  in shoppilot_prod (server/PRODUCTION.md).
- Everything else about the shop (address, payment details, discounts) is set later by the owner in the
  dashboard, or with PATCH /api/v1/shop.
"""
import argparse
import getpass
import os
import re
import sys
from urllib.parse import urlparse

import bcrypt
import psycopg

PHONE = re.compile(r"^\+92[0-9]{10}$")
TEST_DATABASES = {"shoppilot"}          # the test server's demo database: never real shops


def plain_url(url: str) -> str:
    """SQLAlchemy's postgresql+psycopg://... -> psycopg's postgresql://..."""
    return re.sub(r"^postgresql\+\w+://", "postgresql://", url)


def phone(value: str) -> str:
    """0300-1234567, 03001234567 or +923001234567 -> +923001234567."""
    digits = re.sub(r"[^\d+]", "", value)
    if digits.startswith("0"):
        digits = "+92" + digits[1:]
    elif digits.startswith("92"):
        digits = "+" + digits
    if not PHONE.match(digits):
        raise SystemExit(f"{value!r} is not a Pakistani mobile number like 0300-1234567")
    return digits


def hash_secret(secret: str) -> str:
    return bcrypt.hashpw(secret.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def ask_secret(label: str, min_len: int) -> str:
    first = getpass.getpass(f"{label}: ")
    if len(first) < min_len:
        raise SystemExit(f"The {label.lower()} must be at least {min_len} characters")
    if getpass.getpass(f"{label} again: ") != first:
        raise SystemExit(f"The two {label.lower()}s are not the same")
    return first


def create_shop(conn, *, name, city, owner_name, owner_phone, plan, password, shop_phone=None, pin=None) -> dict:
    """Makes the shop and its owner. Returns the new ids. The caller commits."""
    if conn.execute("SELECT 1 FROM users WHERE phone = %s", (owner_phone,)).fetchone():
        raise SystemExit(f"{owner_phone} already has a login: one phone number, one login")
    if conn.execute("SELECT 1 FROM shops WHERE lower(name) = lower(%s)", (name,)).fetchone():
        raise SystemExit(f"A shop called {name!r} already exists")
    shop_id = conn.execute(
        """INSERT INTO shops (name, city, phone, plan, monthly_bill_limit, whatsapp_pin_hash, is_demo)
           VALUES (%s, %s, %s, %s, %s, %s, false) RETURNING id""",
        (name, city, shop_phone, plan, 20 if plan == "free" else None,
         hash_secret(pin) if pin else None)).fetchone()[0]
    user_id = conn.execute(
        "INSERT INTO users (shop_id, name, phone, password_hash, role) VALUES (%s, %s, %s, %s, 'owner') RETURNING id",
        (shop_id, owner_name, owner_phone, hash_secret(password))).fetchone()[0]
    return {"shop_id": shop_id, "user_id": user_id}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make a real shop and its owner's login (production).")
    ap.add_argument("--name", required=True, help="the shop's name as printed on bills")
    ap.add_argument("--city", default="Lahore")
    ap.add_argument("--shop-phone", help="the shop's own number, printed on bills (optional)")
    ap.add_argument("--owner-name", required=True)
    ap.add_argument("--owner-phone", required=True, help="the owner's WhatsApp number: also the login")
    ap.add_argument("--plan", choices=["free", "retail", "wholesale"], default="free",
                    help="free = trial, 20 bills one time; retail (50 bills) and wholesale (130 bills) = never stopped, extra bills are charged")
    ap.add_argument("--pin", action="store_true", help="also ask for the shop PIN for the shared WhatsApp number")
    ap.add_argument("--confirm", action="store_true", help="really make it (without this: dry run)")
    ap.add_argument("--allow-test-database", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Set DATABASE_URL to the production database first (never paste it into a file in the repo)")
    db_name = urlparse(plain_url(url)).path.lstrip("/")
    if db_name in TEST_DATABASES and not args.allow_test_database:
        raise SystemExit(f"DATABASE_URL points at {db_name!r}, the TEST database with demo shops. "
                         "Real shops go in shoppilot_prod.")
    owner_phone = phone(args.owner_phone)
    shop_phone = phone(args.shop_phone) if args.shop_phone else None
    name = args.name.strip()
    if not name or "DEMO" in name.upper():
        raise SystemExit("Give the real shop name (demo shops are made by backend/app/seed_demo.py)")

    print(f"Database:  {db_name}")
    print(f"Shop:      {name} ({args.city}), plan {args.plan}"
          f"{', free trial of 20 bills' if args.plan == 'free' else ', no bill limit'}")
    print(f"Owner:     {args.owner_name.strip()}, login {owner_phone}")
    if not args.confirm:
        with psycopg.connect(plain_url(url)) as conn:
            if conn.execute("SELECT 1 FROM users WHERE phone = %s", (owner_phone,)).fetchone():
                raise SystemExit(f"{owner_phone} already has a login")
        print("\nDRY RUN: nothing was made. Add --confirm to make it.")
        return 0

    password = os.environ.get("SHOP_OWNER_PASSWORD") or ask_secret("Owner password", 10)
    pin = (os.environ.get("SHOP_PIN") or ask_secret("Shop PIN", 4)) if args.pin else None
    with psycopg.connect(plain_url(url)) as conn:          # one transaction: all or nothing
        ids = create_shop(conn, name=name, city=args.city, owner_name=args.owner_name.strip(),
                          owner_phone=owner_phone, plan=args.plan, password=password,
                          shop_phone=shop_phone, pin=pin)
    print(f"\nMade shop {ids['shop_id']} and its owner login. The owner logs in with {owner_phone} and the password.")
    print("Give the password to the owner in person, not in a group chat.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
