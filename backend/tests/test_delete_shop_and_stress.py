"""WBS Week 5 (Ali): Backend fixes - "Add a stress test and a delete-shop script."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from test_bills import API

SCRATCH = "Delete Me Traders (DEMO)"
SCRATCH_PHONE = "+923000000901"


def _scratch_shop_with_everything(client):
    """A throwaway shop that has a row in every kind of table, made through the real API."""
    from app.db import engine
    from app.security import hash_password
    with engine.begin() as conn:
        sid = conn.execute(text("""INSERT INTO shops (name, city, is_demo, payment_details)
                                   VALUES (:n, 'Lahore', true, '[{"method": "cash"}]') RETURNING id"""),
                           {"n": SCRATCH}).scalar_one()
        conn.execute(text("""INSERT INTO users (shop_id, name, phone, password_hash, role)
                             VALUES (:s, 'Scratch Owner (DEMO)', :p, :h, 'owner')"""),
                     {"s": sid, "p": SCRATCH_PHONE, "h": hash_password("demo-password")})
    h = {"Authorization": "Bearer " + client.post(f"{API}/auth/login", json={
        "phone": SCRATCH_PHONE, "password": "demo-password"}).json()["access_token"]}
    p = client.post(f"{API}/products", headers=h, json={
        "category_id": 1, "brand_id": 1, "model": "DEL-1", "display_name": "Delete test fan (DEMO)",
        "retail_price": 5000, "aliases": ["del pankha"]}).json()
    client.post(f"{API}/products/{p['id']}/stock-movements", headers=h, json={"movement_type": "opening", "quantity_change": 10})
    client.patch(f"{API}/products/{p['id']}", headers=h, json={"retail_price": 5200})
    c = client.post(f"{API}/customers", headers=h, json={"name": "Scratch Customer (DEMO)", "phone": "+923000000902",
                                                          "consent": {"status": "opted_in", "method": "in_person"}}).json()
    bills = []
    for i in range(3):
        o = client.post(f"{API}/orders", headers=h, json={"source": "whatsapp_text", "order_text": "1 fan",
                                                          "wa_message_id": f"wamid.DELETE-{sid}-{i}"}).json()
        b = client.post(f"{API}/orders/{o['id']}/draft-bill", headers=h, json={
            "customer_id": c["id"], "items": [{"product_id": p["id"], "text": "fan", "quantity": 1, "match_confidence": 1}]}).json()
        client.post(f"{API}/bills/{b['id']}/send", headers=h)
        bills.append(b["id"])
    client.post(f"{API}/bills/{bills[0]}/confirm", headers=h)
    client.post(f"{API}/bills/{bills[0]}/payments", headers=h, json={"amount": 1000, "method": "cash"})
    client.post(f"{API}/bills/{bills[1]}/payments", headers=h, json={"method": "jazzcash", "proof_media_id": f"DEL-{sid}"})
    client.post(f"{API}/customers/{c['id']}/payments", headers=h, json={"amount": 500, "method": "cash"})
    client.post(f"{API}/bills/{bills[1]}/cancel", headers=h, json={"reason": "test cancel", "refund_payments": True})
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO bot_sessions (phone, shop_id, role, state, bill_id)
                             VALUES ('+923000000903', :s, 'customer', 'waiting_confirm', :b)"""), {"s": sid, "b": bills[2]})
    return sid


def _all_counts(conn):
    from app.delete_shop import SHOP_TABLES
    return {t: conn.execute(text(f"SELECT count(*) FROM {t}")).scalar_one() for t in SHOP_TABLES + ["shops"]}


def test_delete_shop_removes_everything_of_that_shop_only(client):
    from app import delete_shop
    from app.db import engine
    sid = _scratch_shop_with_everything(client)
    with engine.connect() as conn:
        mine = delete_shop.count_rows(conn, sid)
        everyone = _all_counts(conn)
    for table in ("stock_movements", "khata_entries", "payments", "bills", "bill_items", "orders", "message_log",
                  "product_price_history", "product_aliases", "whatsapp_consents", "customers", "products",
                  "audit_logs", "bot_sessions", "users", "shops"):
        assert mine[table] > 0, f"the scratch shop should have rows in {table}"

    with pytest.raises(ValueError):                       # wrong name: nothing happens
        with engine.begin() as conn:
            delete_shop.delete_shop(conn, sid, "Delete Me Traders")
    with engine.connect() as conn:
        assert delete_shop.count_rows(conn, sid) == mine

    with engine.begin() as conn:
        deleted = delete_shop.delete_shop(conn, sid, SCRATCH)
    assert deleted == mine
    with engine.connect() as conn:
        assert sum(delete_shop.count_rows(conn, sid).values()) == 0
        after = _all_counts(conn)
    assert all(after[t] == everyone[t] - mine[t] for t in after), "other shops' rows must not change"
    assert client.post(f"{API}/auth/login", json={"phone": SCRATCH_PHONE, "password": "demo-password"}).status_code == 401


def test_history_is_still_protected_outside_a_shop_deletion(client, abc):
    from app.db import engine
    from test_bills import _ready_bill
    b = _ready_bill(client, abc)                           # make sure there ARE history rows to protect
    assert client.post(f"{API}/bills/{b['id']}/confirm", headers=abc).status_code == 200
    for table in ("stock_movements", "khata_entries"):
        with pytest.raises(Exception) as e:
            with engine.begin() as conn:
                conn.execute(text(f"DELETE FROM {table} WHERE id = (SELECT min(id) FROM {table})"))
        assert "history" in str(e.value)
    with pytest.raises(Exception) as e:                    # lines of a confirmed bill stay protected too
        with engine.begin() as conn:
            conn.execute(text("""DELETE FROM bill_items WHERE id = (SELECT min(i.id) FROM bill_items i
                                 JOIN bills b ON b.id = i.bill_id WHERE b.status = 'confirmed')"""))
    assert "cannot change" in str(e.value)
    with pytest.raises(Exception):                         # the setting for ANOTHER shop does not help
        with engine.begin() as conn:
            conn.execute(text("SELECT set_config('shoppilot.deleting_shop', '999999', true)"))
            conn.execute(text("DELETE FROM khata_entries WHERE id = (SELECT min(id) FROM khata_entries)"))
    with pytest.raises(Exception):                         # and history is never CHANGED, even while deleting
        with engine.begin() as conn:
            sid = conn.execute(text("SELECT shop_id FROM stock_movements ORDER BY id LIMIT 1")).scalar()
            conn.execute(text("SELECT set_config('shoppilot.deleting_shop', :s, true)"), {"s": str(sid)})
            conn.execute(text("UPDATE stock_movements SET reason = 'x' WHERE id = (SELECT min(id) FROM stock_movements)"))


def test_delete_shop_command_dry_run_and_list(client, capsys):
    from app import delete_shop
    assert delete_shop.main(["delete_shop", "--list"]) == 0
    out = capsys.readouterr().out
    assert "ABC Traders (DEMO)" in out and "demo" in out
    from app.db import engine
    with engine.connect() as conn:
        abc = conn.execute(text("SELECT id FROM shops WHERE name = 'ABC Traders (DEMO)'")).scalar()
        before = delete_shop.count_rows(conn, abc)
    assert delete_shop.main(["delete_shop", "--shop-id", str(abc)]) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and '--confirm "ABC Traders (DEMO)"' in out
    assert delete_shop.main(["delete_shop", "--shop-id", str(abc), "--confirm", "abc traders"]) == 1
    with engine.connect() as conn:
        assert delete_shop.count_rows(conn, abc) == before                    # nothing deleted


def test_stress_many_bills_and_double_taps_at_once(client):
    """30 bills made 8 at a time, every Confirm tapped twice in a shuffled crowd, cash on every 4th bill."""
    from app import stress_test
    from app.main import app
    result = stress_test.run(lambda: TestClient(app), "0300-0000001", "demo-password", bills=30, workers=8)
    assert result["passed"], result["checks"]
    assert result["requests"] > 30 * 4


def test_stress_refuses_a_real_shop(client):
    from app import stress_test
    from app.db import engine
    from app.main import app
    with engine.begin() as conn:
        conn.execute(text("UPDATE shops SET is_demo = false WHERE name = 'XYZ Electronics (DEMO)'"))
    try:
        with pytest.raises(SystemExit) as e:
            stress_test.run(lambda: TestClient(app), "0300-0000002", "demo-password", bills=2, workers=1)
        assert "REAL shop" in str(e.value)
    finally:
        with engine.begin() as conn:
            conn.execute(text("UPDATE shops SET is_demo = true WHERE name = 'XYZ Electronics (DEMO)'"))
