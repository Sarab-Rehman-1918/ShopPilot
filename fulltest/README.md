# Full test

Owner: Abdul Hannan. WBS Week 4 (21-27 Dec 2026), task "Full test".

The WBS asks for 30 text and 20 voice orders to go through the whole flow on the test server, from
forward to confirm, payment and delivery, with stock and khata checked by hand.

## What is here

| File | What it does |
|---|---|
| `full_test_set.json` | The 50 orders: 30 text (F01-F30) and 20 voice (F31-F50) for ABC Traders (DEMO) |
| `make_set.py` | Makes the set from the demo catalogue and the 3 demo customers (always the same 50 orders) |
| `run_full_test.py` | Runs every order through the backend and checks each step |
| `tests/test_full_test.py` | Runs all 50 in the automatic tests too, on every push |

Each order is paid in one of five ways, in turn: cash in full, screenshot marked Paid, udhaar,
half in cash, screenshot marked Not paid. One order in 5 has a Change from the customer, and one in 7
has Confirm tapped twice.

## What is checked for each order

1. Order saved, draft bill made. Every line's rate (retail, or wholesale for a dealer), discount and
   total, and the bill total, are worked out again by the script and compared.
2. Invoice sent. If there is a Change: the new quantities, the new total, and the invoice sent again.
3. Confirm. Only one bill number, even when Confirm is tapped twice.
4. Stock: down by exactly the quantity sold.
5. Khata: up by the bill total at Confirm. A screenshot changes nothing until the shopkeeper taps Paid.
   After payment, the khata goes down by the money really received, and the bill's paid, due and
   payment status are right.
6. Delivered. A second Delivered is refused, and stock and khata do not change.

Every stock and khata number (before and after) goes into a CSV, so the numbers can be checked by
hand, as the WBS asks. Copy the results into the Order checks tab of the test plan.

## How to run it

On your own computer (backend running on port 8000):

    py fulltest/run_full_test.py

On the test server:

    py fulltest/run_full_test.py --base https://<test server>/api/v1 --yes

- It refuses to run on a shop that is not a DEMO shop.
- On a shared server it needs `--yes`, because it adds 50 bills and takes stock out of the demo
  shop. Tell the team first, and reset the demo data afterwards (backend/README.md).
- `--only F01,F02` runs a few orders. Results go to `fulltest/results/` (not committed).

## What this does not test yet

Until the bot and the parser are on the test server, the script plays their part: it takes the
right answer for each order from the test set. When they are ready, the same 50 orders are sent from
the test phones (voice orders read aloud), and the parser's answers are compared with the set.

Abbas's 100 test orders (Week 1) are about chargers and cables. The demo shops now hold an appliance
catalogue, so those orders would not match any product. This set uses the appliance catalogue
instead. If the demo catalogue changes, run `py fulltest/make_set.py` again (a test fails until you do).
