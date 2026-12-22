"""Customer finder tests. Run from the repo root:  py -m pytest ai/tests"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai.customer_finder import Customer, find_customer, words  # noqa: E402
from ai.eval_customer_finder import load_test_customers, run  # noqa: E402

CUSTOMERS = load_test_customers()
BY_NAME = {c.name: c for c in CUSTOMERS}


def found(typed):
    r = find_customer(typed, CUSTOMERS)
    assert r.status == "found", (typed, r.status, [c.name for c in r.choices])
    return next(c.name for c in CUSTOMERS if c.id == r.customer_id)


def test_every_test_order_finds_the_right_customer():
    wrong = [r for r in run() if r["got"] != r["want"]]
    assert wrong == []


@pytest.mark.parametrize("typed, name", [
    ("Kamran Raza", "Kamran Raza"),
    ("kamran raza bhai", "Kamran Raza"),
    ("Kamraan Raza", "Kamran Raza"),             # spelling mistake
    ("Butt sahib", "Kamran Butt"),               # family name only
    ("Mirza Batteries", "Kashif Mirza"),         # business name
    ("bilal hall road ke liye", "Bilal Ahmed"),  # name and area
    ("Mr. Waqas", "Waqas Javed"),
    ("Faisal Mehmood", "Faisal Mehmood"),
])
def test_finds_one_customer(typed, name):
    assert found(typed) == name


@pytest.mark.parametrize("typed, choices", [
    ("Kamran", {"Kamran Raza", "Kamran Butt", "Kamran Akhtar"}),
    ("Sana baji", {"Sana Iqbal", "Sana Malik"}),
    ("Mahmood", {"Tahir Mahmood", "Tariq Mahmood"}),  # exact fits only: Faisal Mehmood is not asked about
    ("Hall Road", {"Kamran Butt", "Bilal Ahmed", "Nadeem Shah", "Asif Nawaz", "Tariq Mahmood"}),
])
def test_asks_when_several_fit(typed, choices):
    r = find_customer(typed, CUSTOMERS)
    assert r.status == "ask" and r.customer_id is None
    assert {c.name for c in r.choices} == choices


def test_new_customer_and_no_name():
    assert find_customer("Saleem", CUSTOMERS).status == "new"
    assert find_customer("Kamran Qureshi Gulberg", CUSTOMERS).status == "new"  # no one has all three
    assert find_customer(None, CUSTOMERS).status == "no_name"
    assert find_customer("bhai ke liye", CUSTOMERS).status == "no_name"


def test_takes_rows_from_the_api():
    rows = [{"id": 7, "name": "Usman Ghani", "business_name": "Ghani Mobile Center", "area": "Anarkali",
             "phone": "+923000000109", "customer_type": "shop"}]
    r = find_customer("ghani mobile", rows)
    assert r.status == "found" and r.customer_id == 7


def test_ask_shows_at_most_five():
    many = [Customer(id=n, name=f"Kamran {s}") for n, s in enumerate("Raza Butt Akhtar Qureshi Iqbal Shah Malik".split())]
    assert len(find_customer("Kamran", many).choices) == 5


def test_words_drop_filler_and_punctuation():
    assert words("Sana baji ke liye,") == ["sana"]
    assert words("For Mr. Saleem:") == ["saleem"]
