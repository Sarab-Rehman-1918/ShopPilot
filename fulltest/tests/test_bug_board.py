"""Tests for fulltest/bug_board.py (WBS Week 5, "Bugs and retests"), on made-up issues (no internet)."""
from datetime import datetime, timedelta, timezone

from fulltest import bug_board as bb

NOW = datetime(2027, 1, 2, 18, 0, tzinfo=timezone.utc)


def issue(n, title, labels=(), owner=None, state="open", created="2026-12-29T10:00:00Z", closed=None, body=""):
    return {"number": n, "title": title, "labels": [{"name": x} for x in ("bug", *labels)],
            "assignees": [{"login": owner}] if owner else [], "state": state, "created_at": created,
            "closed_at": closed, "state_reason": "completed" if closed else None, "body": body,
            "html_url": f"https://github.com/x/y/issues/{n}"}


FIXED = {4: NOW - timedelta(hours=30), 5: NOW - timedelta(hours=3), 6: datetime(2026, 12, 30, 9, tzinfo=timezone.utc)}
ISSUES = [
    issue(1, "[Bug] Khata counted twice", ["P0"], "ali-khan"),
    issue(2, "[Bug] Wrong Urdu word", [], None, body="### Level\n\nP2\n\n### Test case\n\n_No response_"),
    issue(3, "[Bug] Fan price wrong", ["P1"], None, body="### Test case\n\nF17\n"),
    issue(4, "[Bug] PDF cut off", ["P1", "retest"], "hannan"),
    issue(5, "[Bug] Report slow", ["P2", "retest"], "ali-khan"),
    issue(6, "[Bug] Stock not down", ["P0"], "ali-khan", state="closed", closed="2026-12-30T15:00:00Z"),
    issue(7, "[Bug] No level here", [], "sarab"),
    {"number": 8, "pull_request": {}, "title": "a PR", "labels": [{"name": "bug"}]},
]


def test_daily_lists():
    todo, rows = bb.board([i for i in ISSUES if "pull_request" not in i], now=NOW,
                          retest_since=lambda i: FIXED.get(i["number"]))
    nums = {k: [x[0]["number"] if isinstance(x, tuple) else x["number"] for x in v] for k, v in todo.items()}
    assert nums["open_p0"] == [1]
    assert nums["no_level"] == [7]                       # 2 has its level in the bug form
    assert nums["no_owner"] == [2, 3]
    assert nums["retest_late"] == [4]                    # 30 hours: more than a day
    assert nums["retest_ok"] == [5]
    by_id = {r["Bug ID"]: r for r in rows}
    assert by_id["#2"]["Level"] == "P2" and by_id["#2"]["Test case"] == ""
    assert by_id["#3"]["Test case"] == "F17"
    assert by_id["#4"]["Status"] == "Fixed - retest"
    assert by_id["#6"]["Status"] == "Closed" and by_id["#6"]["Days to retest"] == 0.2
    assert by_id["#1"]["What happened"] == "Khata counted twice"


def test_pull_requests_are_not_bugs():
    pages = {1: ISSUES}
    got = bb.fetch_issues("x/y", get=lambda url: pages.get(int(url.rsplit("=", 1)[1]), []))
    assert [i["number"] for i in got] == [1, 2, 3, 4, 5, 6, 7]


def test_retest_time_is_when_the_label_was_last_added():
    events = [{"event": "labeled", "label": {"name": "retest"}, "created_at": "2026-12-30T08:00:00Z"},
              {"event": "unlabeled", "label": {"name": "retest"}, "created_at": "2026-12-30T12:00:00Z"},
              {"event": "labeled", "label": {"name": "retest"}, "created_at": "2026-12-31T09:30:00Z"},
              {"event": "labeled", "label": {"name": "P1"}, "created_at": "2027-01-01T09:30:00Z"}]
    assert bb.label_added_at("x/y", 4, "retest", get=lambda url: events) == datetime(2026, 12, 31, 9, 30, tzinfo=timezone.utc)
