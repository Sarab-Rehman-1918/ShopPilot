# Test data (demo)

**Week 1 shared file.** 100 test orders and 30 test customers for testing the parser, product matcher, customer finder and the full order flow.

**Everything here is fake.** The names are made up, the phone numbers are placeholders (`+92300000xxxx`), and the products come from the demo appliance catalogue, [backend/db/demo/demo_catalogue_appliances.csv](../../backend/db/demo/demo_catalogue_appliances.csv).

## Files
| File | What it is |
|---|---|
| `test_customers.csv` | 30 customers, in the customers CSV import columns: `name, customer_type, business_name, phone, area` |
| `test_orders.json` | 100 messages, each with the correct answer |
| `check_test_data.py` | Checks the orders against the parser format, the catalogue and the customers. Run it after every edit: `py check_test_data.py` (needs `pip install -r ../../ai/requirements.txt`). |

## Mix
| | Count |
|---|---|
| Roman Urdu / Urdu / English | 50 / 25 / 25 |
| Orders | 84 (113 items) |
| Stock, khata and deliver commands | 6 / 4 / 3 |
| Not an order or command | 3 |

## One order in `test_orders.json`
```json
{
  "id": "T003",
  "language": "roman_urdu",
  "message": "2 TCL 55P7L LED bhej do Sana baji ko, cash",
  "expected": { "intent": "order", "customer_name": "Sana", "payment": "cash", "items": [ ... ], "note": null },
  "customer_match": "ask",
  "item_matches": [ { "match": "TCL 55P7L 4K QLED 55 inch LED TV" } ]
}
```
| Field | Meaning |
|---|---|
| `expected` | The exact parser answer, in the format of [ai/parser_schema.py](../../ai/parser_schema.py) |
| `customer_match` | The test customer the customer finder should pick. `"ask"` means two or more fit, so the bot must ask. `"new"` means none fit. `null` means no name was given. |
| `item_matches` | For each item, the catalogue `display_name` the product matcher should pick. If none should be picked, `match` is `null` and `why` is `"several fit"` (ask the shopkeeper) or `"not in catalogue"` (flag as unknown). |
| `voice` | Present on 30 orders: which member records it, and whether to record it with background noise |

## Included on purpose
- **Names with more than one match:** three Kamrans, two Sanas, two Bilals, two Akhtars, and Tahir vs Tariq Mahmood. Some orders give only the business name ("Mirza Batteries", "Shah Electricals") or the area ("bilal hall road"). Saleem is not a saved customer.
- **Vague items:** "Dawlance dedh ton AC", "TCL 55 inch LED", "Dawlance microwave", "Super Asia geyser", and models sold in more than one version (SA-270, SD-570, EH-640, DBMO 25, DWSI 3122, 9149 Chrome Pro, Mega Flex 30).
- **Items not in the catalogue:** Haier and PEL fridges and freezers, an Orient AC, a Samsung LED, copper pipe, an AC stand, a wall bracket, a voltage stabilizer.
- **Units:** set, adad, darjan, dozen, meter.
- **Hard cases:** number words (ek, do, teen, دو, تین), spelling mistakes ("dawlence", "super asiya"), dedh ton and 55 انچ, mixed payment, delivery notes, and messages with no customer name.

## Voice notes (6 per member)
Read each message aloud the way you would say it in the market. You don't have to read it word for word. Record **with noise** in a busy place (market, road, a shop with a fan running). Record the others somewhere quiet.

Send the voice notes on WhatsApp to the test number, then save them as `M<member>_<id>.ogg` (e.g. `M1_T001.ogg`). Keep the audio files out of the repo.

| Member | Orders (★ = with noise) |
|---|---|
| 1 | T001, T005, T029★, T051★, T076, T090 |
| 2 | T002, T009, T012★, T055★, T046, T080 |
| 3 | T003, T017, T024★, T058★, T047, T085 |
| 4 | T006, T018, T026★, T063★, T049, T092 |
| 5 | T010, T021, T034★, T068★, T045, T086 |

Each member reads at least one Urdu-script order. Read it in spoken Urdu.
