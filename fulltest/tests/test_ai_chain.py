"""Tests for fulltest/ai_chain.py: the reading chain (Parser -> Customer finder -> Product matcher).
No API key and no database needed: the Parser is replaced by fixed answers."""
import copy
import json

from fulltest import ai_chain

ORDERS = json.loads(ai_chain.ORDERS.read_text(encoding="utf-8"))["orders"]
BY_ID = {o["id"]: o for o in ORDERS}


def test_right_answers_make_every_bill_right():
    rows = ai_chain.run(ORDERS, log=lambda *_: None)
    s = ai_chain.summary(rows)
    assert s["all"]["messages"] == 100 and s["all"]["read right"] == 100
    assert s["all"]["orders"] == 84 and s["all"]["bill right"] == 84
    assert s["voice"]["messages"] == 30                    # the 30 orders the members record
    not_orders = [r for r in rows if r["Bill right"] == ""]
    assert len(not_orders) == 16 and all(r["Notes"].startswith("not an order") for r in not_orders)


def test_a_wrong_reading_is_caught(monkeypatch):
    t001 = BY_ID["T001"]
    wrong = copy.deepcopy(t001["expected"])
    wrong["customer_name"] = "Kamran"                       # three Kamrans: the bot would have to ask
    wrong["items"][1]["quantity"] = 3
    monkeypatch.setattr(ai_chain, "gemini_parser", lambda order, text: wrong)
    row = ai_chain.run([t001], parser="gemini", log=lambda *_: None)[0]
    assert row["Read right"] == "No"
    assert row["Customer right"] == "No" and row["Customer: got"] == "ask"
    assert row["Items right"] == "Yes"                       # the products are still the right ones
    assert row["Bill right"] == "No" and "quantity" in row["Notes"]


def test_a_wrong_product_is_caught(monkeypatch):
    t001 = BY_ID["T001"]
    wrong = copy.deepcopy(t001["expected"])
    wrong["items"][0]["model"] = "GS-99XXXX"                 # a model that is not in the catalogue
    monkeypatch.setattr(ai_chain, "gemini_parser", lambda order, text: wrong)
    row = ai_chain.run([t001], parser="gemini", log=lambda *_: None)[0]
    assert row["Items right"] == "No" and "not in catalogue" in row["Items: got"]
    assert row["Bill right"] == "No"


def test_voice_orders_are_read_from_the_transcript(monkeypatch):
    seen = {}

    def fake(order, text):
        seen[order["id"]] = text
        return order["expected"]

    monkeypatch.setattr(ai_chain, "gemini_parser", fake)
    rows = ai_chain.run([BY_ID["T001"], BY_ID["T003"]], parser="gemini",
                        transcripts={"T001": "kamran raza ke liye ek gree AC ..."}, log=lambda *_: None)
    assert seen == {"T001": "kamran raza ke liye ek gree AC ...", "T003": BY_ID["T003"]["message"]}
    assert [r["Read from"] for r in rows] == ["voice transcript", "written message"]


def test_a_parser_error_counts_as_wrong(monkeypatch):
    monkeypatch.setattr(ai_chain, "gemini_parser",
                        lambda order, text: {"intent": "error", "customer_name": None, "payment": None, "items": [], "note": "x"})
    row = ai_chain.run([BY_ID["T001"]], parser="gemini", log=lambda *_: None)[0]
    assert row["Read right"] == "No" and row["Bill right"] == "No"
