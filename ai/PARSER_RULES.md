# Parser rules

**WBS task:** Parser rules, Week 1 (shared file).  
**Waiting on this:** Draft bill (backend), Parser (ai).
**Files:**

- [parser_schema.py](parser_schema.py): the exact answer, as a Pydantic model
- [parser_examples.json](parser_examples.json): 11 messages, each with its correct answer
- [check_parser_examples.py](check_parser_examples.py): checks that the examples follow the schema

## What the parser does

It reads one message (text, or the transcript of a voice note) and writes down what it says. It does **not**:

- look up products, prices, stock or customers, or
- do any maths except turning number words into numbers.

## The answer

```json
{
  "intent": "order",
  "customer_name": "Kamran",
  "payment": "credit",
  "items": [
    {"text": "2 set Gree dedh ton inverter AC", "item": "ac", "brand": "Gree",
     "model": null, "details": ["1.5 ton", "inverter"], "quantity": 2, "unit": "set"}
  ],
  "note": null
}
```

| Field              | Rule                                                                                                                                                                                                                  |
| ------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `intent`           | `order`, `khata_query`, `stock_query` ("Gree 1.5 ton AC ka stock"), `mark_delivered` or `unknown` for anything else.                                                                                                  |
| `customer_name`    | The name as typed, without bhai, baji, sahib or ke liye. A place that tells people apart stays in the name ("Bilal Hall Road"). Always in English letters with capital first letters. `null` if there is no name.     |
| `payment`          | `credit` (udhaar, khate mein, on credit) or `cash` (cash, naqd). `null` if not said, **or if it is mixed** ("aadha cash"). Mixed payments go in `note`.                                                               |
| `items[].text`     | The exact words of that item from the message, including the quantity.                                                                                                                                                |
| `items[].item`     | The kind of thing, in short lowercase English: ac, led tv, refrigerator, washing machine, geyser. fridge becomes refrigerator, LED becomes led tv, microwave becomes microwave oven, pankha becomes fan and istri becomes iron. If the kind isn't said, use the main word as written ("automatic"). |
| `items[].brand`    | In English letters, with obvious spelling mistakes fixed ("dawlence" and "ڈاؤلینس" become Dawlance). `null` if not said.                                                                                              |
| `items[].model`    | The model code as written ("GS-18PITH11W", "55P7L", "9178"). `null` if not said.                                                                                                                                      |
| `items[].details`  | Other words that pick out the exact product, in English letters and standard form: `1.5 ton` (dedh ton), `55 inch` (55", 55 انچ), `10 kg`, `inverter` (inv), series ("Chrome Pro"), colour, type ("cabinet").       |
| `items[].quantity` | A whole number of 1 or more. "ek" becomes 1 and "teen" becomes 3. **1 if there is no number.** Part of a dozen is counted in pieces with no unit: aadha darjan = 6, dedh darjan = 18, dhai darjan = 30.                                                                                                                        |
| `items[].unit`     | Only if the message says it: set = set, adad = piece, darjan = dozen, dabba or carton = box, jora = pair, meter = metre. `null` otherwise, so the product's own unit is used.                                                   |
| `note`             | Anything useful left over, kept short ("kal subah bhej dena"). `null` if there is nothing.                                                                                                                            |

Item lists by intent:

- `order`: every item asked for
- `stock_query`: the one item asked about
- `khata_query`, `mark_delivered` and `unknown`: empty

## How it fills the database

| Parser answer | Database / API |
|---|---|
| whole answer | `orders.parsed` (JSON) |
| `customer_name` | `orders.customer_name_typed`. The Customer finder then sets `orders.customer_id`. |
| `items[].text` | `bill_items.description` when no product matched. Otherwise use the product's `display_name`. |
| `items[].quantity` and `unit` | `bill_items.quantity` and `bill_items.unit` (see open question 1) |
| *(Product matcher)* `product_id` | `bill_items.product_id` (`null` means an unknown item) |
| *(Product matcher)* `match_confidence` | `bill_items.match_confidence` (0 to 1) |
| *(Product matcher)* `needs_review` | `bill_items.needs_review` |

The parser never sets `product_id` or `match_confidence`. The Product matcher adds them later. Its output shape is `MatchedItem` in `parser_schema.py`.

## Open questions

1. **Unit conversion.** If the order says "2 dozen" but the product is sold by the piece, should Draft bill store `quantity 24, unit piece`? Suggestion: yes. Draft bill converts dozen to 12 pieces, and the parser keeps what was said.

## Products

The examples use the demo appliance catalogue, `backend/db/demo/demo_catalogue_appliances.csv` (ACs, LED TVs, fridges, washing machines, geysers and more). The parser does not read it; the Product matcher does.

## Running the parser

`parser.py` sends one message to Gemini Flash-Lite (structured output, the schema in `parser_schema.py`) and returns a `ParsedMessage`. Set `GEMINI_API_KEY` first; `GEMINI_MODEL` changes the model.

```
pip install -r ai/requirements.txt
py ai/eval_parser.py                 # all 100 test orders, prints a score table
py ai/eval_parser.py --ids T001 T051 # only some orders
py -m pytest ai/tests                # tests with a fake Gemini, no key needed
```

`eval_parser.py` writes every wrong answer to `ai/parser_eval.json` (not kept in git).
