"""New prices (27 Dec 2026): the Free plan is a trial of 20 bills, one time. Paid plans are never stopped."""
import pytest
from sqlalchemy import text

from test_bills import API, _ready_bill

SHOP = "ABC Traders (DEMO)"


@pytest.fixture
def plan(client, abc):
    """Sets the demo shop's plan and limit for one test, then puts them back."""
    from app.db import engine

    def sql(q, **v):
        with engine.begin() as conn:
            return conn.execute(text(q), {"shop": SHOP, **v})
    old = sql("SELECT plan, monthly_bill_limit AS n FROM shops WHERE name = :shop").one()

    def set_plan(name, left=None):
        """left = how many more bills are allowed (None = no limit)"""
        used = sql("SELECT count(*) FROM bills b JOIN shops s ON s.id = b.shop_id "
                   "WHERE s.name = :shop AND b.bill_no IS NOT NULL").scalar()
        sql("UPDATE shops SET plan = :p, monthly_bill_limit = :n WHERE name = :shop",
            p=name, n=None if left is None else used + left)
    set_plan.sql = sql
    yield set_plan
    sql("UPDATE shops SET plan = :p, monthly_bill_limit = :n WHERE name = :shop", p=old.plan, n=old.n)


def _confirm(client, h, bill):
    return client.post(f"{API}/bills/{bill['id']}/confirm", headers=h)


def test_a_new_shop_starts_with_20_bills(client):
    from app.db import engine
    with engine.connect() as conn:
        row = conn.execute(text("INSERT INTO shops (name) VALUES ('New trial shop') RETURNING plan, monthly_bill_limit")).one()
        conn.rollback()
    assert tuple(row) == ("free", 20)


def test_the_last_trial_bill_works_and_the_next_is_refused(client, abc, plan):
    last, one_more = _ready_bill(client, abc), _ready_bill(client, abc)
    plan("free", left=1)
    assert _confirm(client, abc, last).status_code == 200
    r = _confirm(client, abc, one_more)
    assert r.status_code == 409 and r.json()["error"]["code"] == "bill_limit_reached"
    assert client.get(f"{API}/bills/{one_more['id']}", headers=abc).json()["bill_no"] is None


def test_a_new_month_does_not_give_20_more_trial_bills(client, abc, plan):
    old, new = _ready_bill(client, abc), _ready_bill(client, abc)
    assert _confirm(client, abc, old).status_code == 200
    plan.sql("UPDATE bills SET confirmed_at = confirmed_at - interval '40 days' "
             "WHERE shop_id = (SELECT id FROM shops WHERE name = :shop) AND confirmed_at IS NOT NULL")
    try:
        plan("free", left=0)
        assert _confirm(client, abc, new).status_code == 409            # last month's bills still count
        plan("retail", left=0)
        assert _confirm(client, abc, new).status_code == 200            # a paid plan counts this month only
    finally:
        plan.sql("UPDATE bills SET confirmed_at = confirmed_at + interval '40 days' "
                 "WHERE shop_id = (SELECT id FROM shops WHERE name = :shop) AND confirmed_at < now() - interval '39 days'")


@pytest.mark.parametrize("name", ["retail", "wholesale"])
def test_a_paid_shop_is_never_stopped(client, abc, plan, name):
    plan(name)
    assert _confirm(client, abc, _ready_bill(client, abc)).status_code == 200
