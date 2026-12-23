"""Tests for fulltest/demo_check.py with made-up API answers (no server, no database)."""
from fulltest import demo_check as dc
from fulltest.run_full_test import ApiError

CLEAN = [
    {"id": 1, "bill_no": 1, "status": "confirmed", "payment_status": "partial", "is_delivered": True,
     "needs_review": False, "customer": {"name": "Bilal Ahmed (DEMO)"}},
    {"id": 2, "bill_no": None, "status": "sent", "payment_status": None, "is_delivered": False,
     "needs_review": False, "customer": {"name": "Usman Raza (DEMO)"}},
    {"id": 3, "bill_no": None, "status": "draft", "payment_status": None, "is_delivered": False,
     "needs_review": True, "customer": {"name": "Sana Iqbal (DEMO)"}},
]


class FakeApi:
    def __init__(self, phone, bills):
        self.phone, self.bills = phone, bills

    def call(self, method, path, body=None, expect=(200, 201)):
        if path == "/shop":
            return {"name": "ABC Traders (DEMO)" if self.phone == dc.ABC else "XYZ Electronics (DEMO)", "is_demo": True}
        if path.startswith("/bills?"):
            items = self.bills if self.phone == dc.ABC else []
            return {"items": items, "total": len(items)}
        if path.startswith("/bills/"):
            return {"code": "not_found"}           # XYZ asking for ABC's bill: 404
        raise AssertionError(path)


def results(bills):
    return {what: r for r, what, _ in dc.demo_data(lambda phone, pw: FakeApi(phone, bills), "pw")}


def test_clean_demo_data_passes():
    assert set(results(CLEAN).values()) == {dc.PASS}


def test_a_rehearsal_that_was_not_cleaned_up_fails():
    extra = CLEAN + [{"id": 9, "bill_no": 2, "status": "confirmed", "customer": {"name": "Bilal Ahmed (DEMO)"}}]
    r = results(extra)
    assert r["ABC has exactly the 3 demo bills"] == dc.FAIL


def test_an_expired_invoice_fails():
    old = [dict(b, status="expired") if b["id"] == 2 else b for b in CLEAN]
    assert results(old)["Usman: invoice sent, waiting for Confirm"] == dc.FAIL


def test_no_login_means_reset():
    def api_for(phone, pw):
        raise ApiError(401, {"code": "wrong_login"})
    rows = dc.demo_data(api_for, "pw")
    assert rows[0][0] == dc.FAIL and "reset" in rows[0][2]
