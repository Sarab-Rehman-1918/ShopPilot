"""Product matcher tests. Run from the repo root:  py -m pytest ai/tests
They use the demo appliance catalogue (backend/db/demo/demo_catalogue_appliances.csv)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from ai.eval_product_matcher import CATALOGUE  # noqa: E402

if not CATALOGUE.exists():
    pytest.skip("demo appliance catalogue not in this checkout", allow_module_level=True)

from ai.eval_product_matcher import load_catalogue, run  # noqa: E402
from ai.parser_schema import OrderItem  # noqa: E402
from ai.product_matcher import Product, match_item, squash  # noqa: E402

PRODUCTS = load_catalogue()


def item(kind, brand=None, model=None, details=(), text="x"):
    return OrderItem(text=text, item=kind, brand=brand, model=model, details=list(details))


def name_of(result):
    return next(p.display_name for p in PRODUCTS if p.id == result.matched.product_id)


def test_every_test_order_item_matches():
    wrong = [r for r in run() if r["got"] != r["want"]]
    assert wrong == []


@pytest.mark.parametrize("model, name", [
    ("DW-295", "Dawlance DW-295 Microwave Oven"),
    ("dw 295", "Dawlance DW-295 Microwave Oven"),          # spaces and case do not matter
    ("55P7L", "TCL 55P7L 4K QLED 55 inch LED TV"),         # not 55P79L
    ("GW-JL500FS", "Gree GW-JL500FS/FC Water Dispenser"),  # part of a slash name
    ("9101", "Dawlance 9101.0 Bedroom Refrigerator"),     # catalogue writes 9101.0
])
def test_model_code_finds_one_product(model, name):
    r = match_item(item("x", model=model), PRODUCTS)
    assert r.status == "found" and name_of(r) == name
    assert r.matched.match_confidence == 1.0 and not r.matched.needs_review


def test_brand_spelling_mistake_still_fits():
    r = match_item(item("microwave oven", brand="Dawlence", model="DW-295"), PRODUCTS)
    assert r.status == "found"


def test_details_pick_one_version():
    r = match_item(item("deep freezer", brand="Dawlance", model="DF-400", details=["inverter"]), PRODUCTS)
    assert r.status == "found" and name_of(r) == "Dawlance DF-400 Inverter Stucco Deep Freezer"
    r = match_item(item("deep freezer", brand="Dawlance", model="DF-400"), PRODUCTS)
    assert r.status == "several" and len(r.choices) == 4 and r.matched.needs_review


def test_vague_item_asks_the_shopkeeper():
    r = match_item(item("ac", brand="Dawlance", details=["1.5 ton"]), PRODUCTS)
    assert r.status == "several" and r.matched.product_id is None
    assert all("1.5 ton" in p.display_name for p in r.choices)


def test_unknown_brand_or_kind_is_not_found():
    assert match_item(item("refrigerator", brand="Haier"), PRODUCTS).status == "not_found"
    assert match_item(item("copper pipe"), PRODUCTS).status == "not_found"
    r = match_item(item("ac stand"), PRODUCTS)
    assert r.status == "not_found" and r.matched.match_confidence == 0


def test_kind_without_brand_or_model():
    assert match_item(item("geyser"), PRODUCTS).status == "several"
    assert match_item(item("ac", details=["4 ton"]), PRODUCTS).status == "several"   # three 4 ton cabinets


def test_one_product_with_a_wrong_detail_is_flagged():
    r = match_item(item("led tv", brand="TCL", model="55P7L", details=["65 inch"]), PRODUCTS)
    assert r.status == "found" and r.matched.needs_review and r.matched.match_confidence < 1


def test_product_from_api_row():
    row = {"id": 42, "display_name": "Gree GS-18PITH11W Split 1.5 ton AC", "model": "GS-18PITH11W",
           "variant": "", "brand": {"id": 3, "name": "Gree"}, "category": {"id": 1, "name": "Air Conditioner"},
           "aliases": ["Gree 1.5 ton AC", "dedh ton"]}
    p = Product.from_row(row)
    assert (p.brand, p.category) == ("Gree", "Air Conditioner")
    r = match_item(item("ac", brand="Gree", details=["1.5 ton"]), [p])
    assert r.status == "found" and r.matched.product_id == 42


def test_squash():
    assert squash("GW-JL500FS / FC") == "gwjl500fsfc"


@pytest.mark.parametrize("parsed, name", [
    (item("microwave oven", "Dawlance", "DW 230 QP"), "Dawlance DW 230 QB Microwave Oven"),   # one letter off
    (item("ac", "Gree", "GF 24 ESH", ["2 ton"]), "Gree GF-24ISH (T3) Floor standing 2 ton AC"),
    (item("air purifier", "Gree", "GA-170"), "Gree GA-170W1 Air Purifier"),                    # code cut short
    (item("ac", "Dawlance", None, ["Prime Pure Sense", "1.5 ton", "inverter"]),
     "Dawlance Prima PurSense Inverter 30 Split 1.5 ton AC"),
    (item("ac", "Dawlance", "Prime PureSense", ["1.5 ton", "inverter"]),                       # series as model
     "Dawlance Prima PurSense Inverter 30 Split 1.5 ton AC"),
])
def test_one_close_product_is_used_and_marked(parsed, name):
    r = match_item(parsed, PRODUCTS)
    assert r.status == "close" and name_of(r) == name
    assert r.matched.match_confidence == 0.8 and not r.matched.needs_review


@pytest.mark.parametrize("kind, brand, model", [
    ("water dispenser", "EcoStar", "WD-460F"),   # only WD-450F looks like it
    ("room heater", "Gree", "GEH-900"),          # only GEH-800 looks like it
    ("led tv", "TCL", "55P8L"),
])
def test_other_digits_are_never_chosen(kind, brand, model):
    r = match_item(item(kind, brand, model), PRODUCTS)
    assert r.status == "not_found" and r.matched.product_id is None and r.matched.needs_review
    assert r.choices   # look-alikes to show the shopkeeper


def test_several_close_products_are_asked_about():
    r = match_item(item("geyser", "Super Asia", "E630"), PRODUCTS)
    assert r.status == "several" and r.matched.product_id is None and len(r.choices) >= 3


def test_close_series_never_changes_the_size():
    r = match_item(item("ac", "Dawlance", None, ["Prime Pure Sense", "1 ton"]), PRODUCTS)
    assert r.matched.product_id is None and r.matched.needs_review   # sold in 1.5 ton only


def test_another_series_with_the_same_size_is_not_close():
    without = [p for p in PRODUCTS if p.model != "ELEGANCE PRO INVERTER 15"]
    r = match_item(item("ac", "Dawlance", "ELEGANCE PRO INVERTER 15"), without)
    assert r.matched.product_id is None and r.matched.needs_review


@pytest.mark.parametrize("model, details", [("9169 WB Avante GD", []), ("9169 WB", ["Avante GD"]), ("9169", ["WB", "Avante GD"])])
def test_a_whole_long_code_is_not_confused_with_a_longer_one(model, details):
    r = match_item(item("refrigerator", "Dawlance", model, details), PRODUCTS)
    assert r.status == "found" and name_of(r) == "Dawlance 9169 WB Avante GD Refrigerator"
