"""Launch check (WBS Week 5, "Production launch", Hannan): is a ShopPilot server ready for real shops?

It only reads (GET and OPTIONS requests). It changes nothing and never logs in, so it is safe to run on
the production server at any time, and on the test server to see what is still missing.

    py server/launch_check.py https://<server>
    py server/launch_check.py https://<server> --release v0.5.0 --origin https://<dashboard address>
    py server/launch_check.py https://<server> --test-server        (the test server: no release, demo data)

Each line is PASS, FAIL (must be fixed before launch) or WARN (should be fixed, not blocking).
It exits with 1 if anything FAILs, so it can run in GitHub Actions after a release.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

PASS, FAIL, WARN = "PASS", "FAIL", "WARN"


def http(method, url, headers=None):
    """(status, headers, body bytes). A redirect is NOT followed, so http -> https can be seen."""

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    req = urllib.request.Request(url, method=method, headers=headers or {})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, {}, str(e).encode()


def as_json(body):
    try:
        return json.loads(body)
    except ValueError:
        return None


def check(base, fetch=http, release=None, origin=None, test_server=False):
    """Returns a list of (result, what, detail)."""
    base = base.rstrip("/")
    out = []

    def add(ok, what, detail="", warn_only=False):
        out.append((PASS if ok else (WARN if warn_only else FAIL), what, detail))
        return ok

    # 1. The server answers and every part is switched on
    s, _, b = fetch("GET", base + "/health")
    h = as_json(b) or {}
    if not add(s == 200 and h.get("status") == "ok", "Server answers /health", f"HTTP {s}"):
        return out
    parts = h.get("parts", {})
    add(str(parts.get("backend", "")).startswith("on"), "Backend is on", parts.get("backend", "missing"))
    add(str(parts.get("bot", "")).startswith("on"), "WhatsApp bot is on", parts.get("bot", "missing"),
        warn_only=test_server)
    add(h.get("version") not in (None, "", "dev"), "Version is a real build", str(h.get("version", ""))[:12])
    if not test_server:
        if release:
            add(h.get("release") == release, f"Release is {release}", h.get("release", "no release shown"))
        else:
            add(bool(h.get("release")), "A release tag is live", h.get("release", "no release shown"))

    # 2. Database
    s, _, b = fetch("GET", base + "/api/v1/health")
    a = as_json(b) or {}
    add(s == 200 and a.get("database") == "ok", "Database answers", f"HTTP {s}, database {a.get('database')}")

    # 3. HTTPS: plain http must not serve the app
    if base.startswith("https://"):
        s, hd, _ = fetch("GET", "http://" + base[len("https://"):] + "/health")
        add(s in (301, 302, 307, 308) and hd.get("location", "").startswith("https://"),
            "Plain http is sent to https", f"HTTP {s}" if s else "no answer on http (also fine)",
            warn_only=(s == 0))
    else:
        add(False, "Address uses https", base, warn_only=test_server)

    # 4. Things that must stay closed
    s, _, _ = fetch("GET", base + "/api/v1/bills")
    add(s == 401, "Bills need a login", f"HTTP {s}")
    s, _, _ = fetch("GET", base + "/api/v1/customers")
    add(s == 401, "Customers need a login", f"HTTP {s}")
    s, _, _ = fetch("GET", base + "/ops/usage")
    add(s in (401, 403, 404), "Team-only /ops needs the secret", f"HTTP {s}")
    s, _, _ = fetch("GET", base + "/api/v1/docs")
    add(s != 200, "API docs are not public (security finding S4)", f"HTTP {s}", warn_only=True)
    s, _, b = fetch("GET", base + "/bot/webhook?hub.mode=subscribe&hub.verify_token=wrong-token&hub.challenge=123")
    if str(parts.get("bot", "")).startswith("on"):
        add(s in (401, 403) and b != b"123", "Webhook refuses a wrong verify token", f"HTTP {s}")

    # 5. The dashboard can call the API (CORS)
    if origin:
        s, hd, _ = fetch("OPTIONS", base + "/api/v1/auth/login",
                         {"Origin": origin, "Access-Control-Request-Method": "POST",
                          "Access-Control-Request-Headers": "content-type,authorization"})
        add(s == 200 and hd.get("access-control-allow-origin") == origin, f"Dashboard {origin} may call the API",
            f"HTTP {s}, allow-origin {hd.get('access-control-allow-origin')}")
    s, hd, _ = fetch("OPTIONS", base + "/api/v1/auth/login",
                     {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    add(hd.get("access-control-allow-origin") not in ("*", "https://evil.example"),
        "Other websites may not call the API", f"allow-origin {hd.get('access-control-allow-origin')}")
    return out


def main():
    ap = argparse.ArgumentParser(description="Read-only launch check of a ShopPilot server.")
    ap.add_argument("base", help="the server address, e.g. https://shoppilot-prod-....azurewebsites.net")
    ap.add_argument("--release", help="the release tag that should be live, e.g. v0.5.0")
    ap.add_argument("--origin", help="the dashboard's address, to check CORS")
    ap.add_argument("--test-server", action="store_true", help="the test server: no release tag, bot may be off")
    args = ap.parse_args()
    rows = check(args.base, release=args.release, origin=args.origin, test_server=args.test_server)
    width = max(len(w) for _, w, _ in rows)
    for result, what, detail in rows:
        print(f"{result}  {what:<{width}}  {detail}")
    fails = sum(r == FAIL for r, _, _ in rows)
    warns = sum(r == WARN for r, _, _ in rows)
    print(f"\n{len(rows) - fails - warns} passed, {fails} failed, {warns} warnings")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
