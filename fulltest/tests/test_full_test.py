"""Runs the Full test (all 50 orders) inside the tests, on the fresh test database with the demo shops.

So every push checks the whole backend flow (order -> draft bill -> send -> change -> confirm ->
payment -> delivery) with stock and khata, and the test set never drifts from the demo catalogue.
Without PostgreSQL it is skipped (in GitHub Actions it must run).
"""
import json
from pathlib import Path

import pytest

from backend.tests.conftest import client  # noqa: F401  (Ali's fixture: the backend on the test database)
from fulltest import make_set, run_full_test as ft

SET = Path(ft.__file__).resolve().parent / "full_test_set.json"


class ClientApi(ft.Api):
    """The same calls as over HTTP, but through FastAPI's TestClient."""

    def __init__(self, client):  # noqa: F811
        super().__init__("/api/v1")
        self.client = client

    def send(self, method, path, body):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        r = self.client.request(method, self.base + path, json=body, headers=headers)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, r.text


def test_set_is_50_orders_30_text_20_voice():
    data = json.loads(SET.read_text(encoding="utf-8"))
    orders = data["orders"]
    assert len(orders) == 50
    assert sum(o["source"] == "whatsapp_text" for o in orders) == 30
    assert sum(o["source"] == "whatsapp_voice" for o in orders) == 20
    assert {o["payment"] for o in orders} == set(make_set.PAYMENTS)
    assert any(o["change"] for o in orders) and any(o["confirm_twice"] for o in orders)


def test_set_file_is_up_to_date(tmp_path, monkeypatch):
    """full_test_set.json must be what make_set.py makes from the demo catalogue today."""
    monkeypatch.setattr(make_set, "OUT", tmp_path / "set.json")
    make_set.main()
    assert (tmp_path / "set.json").read_text(encoding="utf-8") == SET.read_text(encoding="utf-8"), \
        "The demo catalogue changed: run  py fulltest/make_set.py  and commit full_test_set.json"


def test_all_50_orders_pass(client):  # noqa: F811
    rows = ft.run(ClientApi(client), json.loads(SET.read_text(encoding="utf-8")), "demo-password", log=lambda *_: None)
    failed = [f"{r['id']}: {r['problems']}" for r in rows if r["result"] != "Pass"]
    assert not failed, "\n".join(failed)
    assert len(rows) == 50
    assert sum(r["checks"] for r in rows) > 1000


def test_refuses_a_shop_that_is_not_demo(client, monkeypatch):  # noqa: F811
    api = ClientApi(client)
    real = api.call

    def call(method, path, body=None, expect=(200, 201)):
        out = real(method, path, body, expect)
        return {**out, "is_demo": False} if path == "/shop" else out

    monkeypatch.setattr(api, "call", call)
    with pytest.raises(SystemExit, match="not a DEMO shop"):
        ft.run(api, {"shop_phone": "+923000000001", "orders": []}, "demo-password")
