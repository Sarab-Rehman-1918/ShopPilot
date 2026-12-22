"""Daily bug sort (WBS Week 5, "Bugs and retests", Hannan).

"From launch day, sort bugs every day, give each an owner and retest each fix within a day."

Reads the repo's GitHub issues with the label "bug" (public, no login needed) and prints what needs doing
today:
  - bugs with no level (P0, P1, P2) or no owner (assignee): sort them now;
  - open P0 bugs: they stop real bills, so they come first;
  - fixes waiting for a retest (label "retest") for more than a day: retest them today;
  - how many days each closed bug took, from the fix to the retest.

    py fulltest/bug_board.py                      the daily list
    py fulltest/bug_board.py --csv bugs.csv       also a CSV for the Bug log tab of the test plan

How the labels are used is in fulltest/BUGS.md. Only Python is needed.
"""
import argparse
import csv
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone

REPO = "Sarab-Rehman-1918/ShopPilot"
LEVELS = ("P0", "P1", "P2")


def get_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "shoppilot-bug-board"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def fetch_issues(repo=REPO, get=get_json):
    issues, page = [], 1
    while True:
        batch = get(f"https://api.github.com/repos/{repo}/issues?labels=bug&state=all&per_page=100&page={page}")
        issues += [i for i in batch if "pull_request" not in i]
        if len(batch) < 100:
            return issues
        page += 1


def label_added_at(repo, number, label, get=get_json):
    """When the label was last added (from the issue's events), or None."""
    events = get(f"https://api.github.com/repos/{repo}/issues/{number}/events?per_page=100")
    times = [e["created_at"] for e in events if e.get("event") == "labeled" and e.get("label", {}).get("name") == label]
    return parse(times[-1]) if times else None


def parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


def level_of(issue):
    names = {lab["name"] for lab in issue.get("labels", [])}
    for lv in LEVELS:
        if lv in names:
            return lv
    m = re.search(r"### Level\s+(P[012])", issue.get("body") or "")          # from the bug form
    return m.group(1) if m else None


def test_case_of(issue):
    m = re.search(r"### Test case\s+([^\n#]+)", issue.get("body") or "")
    value = m.group(1).strip() if m else ""
    return "" if value == "_No response_" else value


def board(issues, now=None, retest_since=lambda issue: None):
    """Sorts the issues into today's lists and the rows for the Bug log tab."""
    now = now or datetime.now(timezone.utc)
    todo = {"no_level": [], "no_owner": [], "open_p0": [], "retest_late": [], "retest_ok": []}
    rows = []
    for i in sorted(issues, key=lambda i: i["number"]):
        names = {lab["name"] for lab in i.get("labels", [])}
        level = level_of(i)
        owner = ", ".join(a["login"] for a in i.get("assignees") or [])
        is_open = i["state"] == "open"
        fixed_at = retest_since(i) if ("retest" in names or not is_open) else None
        if is_open:
            if level is None:
                todo["no_level"].append(i)
            if not owner:
                todo["no_owner"].append(i)
            if level == "P0":
                todo["open_p0"].append(i)
            if "retest" in names:
                waited = (now - fixed_at).total_seconds() / 86400 if fixed_at else None
                (todo["retest_late"] if waited is None or waited > 1 else todo["retest_ok"]).append((i, waited))
        closed = parse(i.get("closed_at"))
        status = ("Fixed - retest" if "retest" in names else "Open") if is_open else (
            "Closed" if i.get("state_reason") != "not_planned" else "Not a bug")
        days = round((closed - fixed_at).total_seconds() / 86400, 1) if closed and fixed_at else ""
        rows.append({"Bug ID": f"#{i['number']}", "Found on": parse(i["created_at"]).date().isoformat(),
                     "Test case": test_case_of(i), "What happened": i["title"].removeprefix("[Bug] ").strip(),
                     "Level": level or "", "Owner": owner, "Status": status,
                     "Fixed on": fixed_at.date().isoformat() if fixed_at else "",
                     "Retested on": closed.date().isoformat() if closed and not is_open else "",
                     "Days to retest": days, "Link": i["html_url"]})
    return todo, rows


def show(todo, rows):
    def line(i, extra=""):
        lv = level_of(i) or "no level"
        who = ", ".join(a["login"] for a in i.get("assignees") or []) or "NO OWNER"
        return f"  #{i['number']:<4} {lv:<8} {who:<20} {i['title'][:70]}{extra}"

    open_rows = [r for r in rows if r["Status"] in ("Open", "Fixed - retest")]
    print(f"Bugs: {len(rows)} in all, {len(open_rows)} open "
          f"(P0 {sum(r['Level'] == 'P0' for r in open_rows)}, P1 {sum(r['Level'] == 'P1' for r in open_rows)}, "
          f"P2 {sum(r['Level'] == 'P2' for r in open_rows)})\n")
    sections = [
        ("Open P0: fix today, they stop real bills", [line(i) for i in todo["open_p0"]]),
        ("No level yet: add P0, P1 or P2", [line(i) for i in todo["no_level"]]),
        ("No owner yet: assign one person", [line(i) for i in todo["no_owner"]]),
        ("Waiting for a retest for more than a day: retest today",
         [line(i, f"  (waiting {w:.1f} days)" if w is not None else "  (fix date unknown)") for i, w in todo["retest_late"]]),
        ("Waiting for a retest, still inside the day", [line(i, f"  ({w * 24:.0f} h)") for i, w in todo["retest_ok"]]),
    ]
    for head, lines in sections:
        print(f"{head}: {len(lines)}")
        for text in lines:
            print(text)
        print()
    done = [r for r in rows if r["Days to retest"] != ""]
    if done:
        late = [r for r in done if r["Days to retest"] > 1]
        print(f"Closed bugs retested within a day: {len(done) - len(late)} of {len(done)}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Daily bug sort from GitHub issues labelled 'bug'.")
    ap.add_argument("--repo", default=REPO)
    ap.add_argument("--csv", help="also write the Bug log rows to this CSV")
    args = ap.parse_args(argv)
    issues = fetch_issues(args.repo)
    todo, rows = board(issues, retest_since=lambda i: label_added_at(args.repo, i["number"], "retest"))
    show(todo, rows)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["Bug ID"])
            w.writeheader()
            w.writerows(rows)
        print(f"\nBug log rows: {args.csv}")
    return 1 if todo["open_p0"] or todo["retest_late"] else 0


if __name__ == "__main__":
    sys.exit(main())
