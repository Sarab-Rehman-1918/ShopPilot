"""The repo is PUBLIC: anyone can read every file and its whole history. This test fails if a file that
git tracks looks like it holds a real password, token or key. No database needed.

If it fails on a real secret: change the secret at its source first (docs/RUNBOOK.md case J), then
remove it from the file. Deleting the file alone is not enough.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# This file is scanned too, so the examples below are written in pieces and never look like a real secret.
PATTERNS = {
    "WhatsApp / Meta access token": re.compile(r"\bEAA[A-Za-z0-9]{60,}"),
    "Azure publish profile": re.compile(r"<publish[P]rofile\b|userPWD=\"[^\"]{8,}"),
    "Azure storage key": re.compile(r"AccountKey=[A-Za-z0-9+/=]{40,}"),
    "Azure SAS key in an address": re.compile(r"[?&]sig=[A-Za-z0-9%+/=]{30,}"),
    "Private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}"),
    # a real Azure database address with a password in it (examples use USER:PASSWORD@SERVER)
    "Database password": re.compile(r"postgres(?:ql)?(?:\+psycopg)?://[^:/\s]+:(?!PASSWORD@)[^@\s]{6,}@[\w-]+\.postgres\.database\.azure\.com"),
}
NEVER_TRACKED = re.compile(r"(^|/)\.env$|\.publishsettings$|\.dump$|\.pem$|\.pfx$")


def tracked_files() -> list[str]:
    try:
        out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        return [f for f in out.splitlines() if f]
    except (OSError, subprocess.CalledProcessError):           # no git: check every file on disk instead
        return [str(p.relative_to(ROOT)).replace("\\", "/") for p in ROOT.rglob("*")
                if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]


def test_no_secret_files_are_tracked():
    bad = [f for f in tracked_files() if NEVER_TRACKED.search(f)]
    assert not bad, f"These files must never be in the repo: {bad}"


def test_no_secrets_inside_tracked_files():
    found = []
    for name in tracked_files():
        path = ROOT / name
        if not path.is_file() or path.stat().st_size > 5_000_000:
            continue
        try:
            body = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue                                              # pictures, fonts, Word files
        for what, pattern in PATTERNS.items():
            if pattern.search(body):
                found.append(f"{name}: {what}")
    assert not found, "Possible secrets in the public repo:\n" + "\n".join(found)


def test_env_file_is_ignored_by_git():
    assert ".env" in (ROOT / ".gitignore").read_text(encoding="utf-8").split()


def test_the_patterns_catch_real_looking_secrets():
    fake_db = "postgresql+psycopg://admin:S3cret-Pass@" + "shoppilot-db.postgres.database.azure.com:5432/x"
    assert PATTERNS["Database password"].search(fake_db)
    assert not PATTERNS["Database password"].search(fake_db.replace("admin:S3cret-Pass", "USER:PASSWORD"))
    assert PATTERNS["Azure publish profile"].search("<publish" + "Profile profileName=x")
    assert PATTERNS["WhatsApp / Meta access token"].search("EAA" + "x1" * 40)
    assert PATTERNS["Azure SAS key in an address"].search("https://a.blob.core.windows.net/b?sp=cw&sig=" + "A" * 40)
