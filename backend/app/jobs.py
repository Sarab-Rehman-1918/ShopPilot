"""Jobs that run on a timer (WBS Draft bill: "Unconfirmed invoices expire after 24 hours").

Run from inside backend/:
    python -m app.jobs expire-bills

It marks every shop's sent invoices whose time is over as 'expired' and prints how many.
The API also does this for a shop whenever its bills are read, sent or confirmed, so a late job
never shows a wrong status. A timer (e.g. a GitHub Actions schedule, WBS "Payments and jobs" W4)
can run this every 15 minutes against the online database.
"""
import sys

from sqlalchemy import text

from .db import engine


def expire_bills() -> int:
    with engine.begin() as conn:
        return conn.execute(text("SELECT expire_old_bills()")).scalar_one()


def main(argv: list[str]) -> int:
    if argv[1:] != ["expire-bills"]:
        print("Usage: python -m app.jobs expire-bills")
        return 2
    n = expire_bills()
    print(f"Expired {n} invoice(s) that were not confirmed in time.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
