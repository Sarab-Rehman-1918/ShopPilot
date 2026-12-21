"""Load a product catalogue CSV into one shop, through the real CSV upload (WBS Week 5, "Production launch":
"load the electronics catalogue").

    py server/load_catalogue.py --base https://<server>/api/v1 --phone 0300-1234567 --csv catalogue.csv
        DRY RUN: the backend checks every row and lists the problems. Nothing is saved.
    py server/load_catalogue.py ... --confirm "Exact Shop Name"
        Saves the rows, only if the shop name is typed exactly (so it never goes into the wrong shop).

It logs in as the shop's owner. The password is asked for without showing it (or read from
CATALOGUE_PASSWORD). The CSV columns are the ones of POST /products/import (backend/README.md): at least
category, model, display_name and retail_price. Loading the same file twice does not make doubles: rows
already there are reported, not added again. Only Python is needed.
"""
import argparse
import getpass
import json
import os
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fulltest.run_full_test import Api  # noqa: E402  (the same small HTTP client as the Full test)


def phone(value: str) -> str:
    digits = re.sub(r"[^\d+]", "", value)
    return "+92" + digits[1:] if digits.startswith("0") else digits


def multipart(field: str, filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: text/csv\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


class UploadApi(Api):
    def upload(self, path, filename, content):
        import urllib.error
        import urllib.request
        body, ctype = multipart("file", filename, content)
        req = urllib.request.Request(self.base + path, data=body, method="POST")
        req.add_header("Content-Type", ctype)
        req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw.decode(errors="replace")


def load(api, csv_name, content, confirm_name=None, log=print):
    """Dry run, then (if confirm_name is the shop's exact name) the real upload. Returns the last answer."""
    shop = api.call("GET", "/shop")
    log(f"Shop: {shop['name']} (id {shop['id']}{', DEMO' if shop.get('is_demo') else ''})")
    status, dry = api.upload("/products/import?dry_run=true", csv_name, content)
    if status != 200:
        raise SystemExit(f"The backend refused the file (HTTP {status}): {dry}")
    log(f"Dry run: {dry['rows_ok']} of {dry['rows_total']} rows are fine, {dry['rows_with_errors']} have problems")
    for e in dry["errors"][:50]:
        log(f"  row {e['row']} ({e['column']}): {e['message']}")
    if len(dry["errors"]) > 50:
        log(f"  ... and {len(dry['errors']) - 50} more")
    if confirm_name is None:
        log("\nDRY RUN: nothing was saved. Fix the rows above, or add --confirm \"<exact shop name>\" to save the good rows.")
        return dry
    if confirm_name != shop["name"]:
        raise SystemExit(f"--confirm must be the exact shop name: {shop['name']!r}. Nothing was saved.")
    status, done = api.upload("/products/import", csv_name, content)
    if status != 200:
        raise SystemExit(f"The upload failed (HTTP {status}): {done}")
    log(f"Saved: {done['rows_ok']} rows. Not saved: {done['rows_with_errors']} (listed in the dry run).")
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description="Load a product catalogue CSV into one shop.")
    ap.add_argument("--base", required=True, help="the backend address, ending in /api/v1")
    ap.add_argument("--phone", required=True, help="the shop owner's login phone")
    ap.add_argument("--csv", required=True, help="the catalogue file")
    ap.add_argument("--confirm", metavar="SHOP_NAME", help="really save, if this is the shop's exact name")
    args = ap.parse_args(argv)
    path = Path(args.csv)
    content = path.read_bytes()
    api = UploadApi(args.base)
    password = os.environ.get("CATALOGUE_PASSWORD") or getpass.getpass("Owner password: ")
    api.login(phone(args.phone), password)
    load(api, path.name, content, args.confirm)
    return 0


if __name__ == "__main__":
    sys.exit(main())
