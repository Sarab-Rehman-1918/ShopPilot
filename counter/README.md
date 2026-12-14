# counter: the message counter
Owner: Abdul Hannan (WBS Week 3, "Message counter").
"Count every billed message and its cost for each shop, so the team sees the real cost per bill.
 Warn when the monthly budget is near."

## How a message gets a cost
1. The bot sends a message and saves it with Meta's message id: `log_outgoing(...)`.
2. Meta's webhook later says `sent`, `delivered`, `read` or `failed`, with a `pricing` part:
   type `regular` = charged; `free_customer_service` or `free_entry_point` = free.
   The bot hands each status to `record_status(...)`.
3. Ali's database looks up Meta's price for that category and day in `whatsapp_rates`
   (no price is typed in code) and sets `cost_pkr`, but only once the message is **delivered**.
4. `record_status` tells the bot when the shop's spending crosses **80%** of its monthly budget
   (`BUDGET_NEAR`) or **100%** (`BUDGET_REACHED`). Each warning comes once.

A repeated or late webhook never counts a message twice, and `read` costs nothing extra.

## For Sarab (bot)
```python
from backend.app.db import engine
from counter.usage import budget_check, log_outgoing, record_status

# before sending a billed message (invoice, payment check):
with engine.begin() as conn:
    if budget_check(conn, shop_id)["state"] == "reached":
        ...  # send the PDF to the shopkeeper instead, with BUDGET_REACHED

# after Meta answers your send with its message id:
with engine.begin() as conn:
    log_outgoing(conn, shop_id=shop_id, wa_message_id=wamid, to_phone=phone,
                 message_type="template", template_name="invoice_pdf", bill_id=bill_id)

# in the webhook, for every item of value["statuses"]:
with engine.begin() as conn:
    result = record_status(conn, status)
if result["warn"]:
    await send_text(shopkeeper_phone, result["text"])      # BUDGET_NEAR or BUDGET_REACHED, already filled in
```
Link the invoice and payment-check messages to their bill (`bill_id`), so the real cost per bill can be counted.

## For Shahwaiz (dashboard)
`GET /api/v1/messages/usage?month=2026-12` (logged in; empty month = this month) returns the fields in Ali's
API list, plus:
- `budget_state`: `no_budget`, `ok`, `near` or `reached`; `budget_used_pct`
- `confirmed_bills`, `cost_per_confirmed_bill_pkr`: this month's cost ÷ bills confirmed this month
- `message_cost_per_bill_pkr`: the average cost of the messages linked to one bill (invoice, payment check, ...)

The shopkeeper sets the budget with `PATCH /api/v1/shop` → `monthly_message_budget_pkr` (`null` = no budget).

## For the team (finance)
`GET /ops/usage?month=2026-12` with the header `X-Jobs-Secret` returns every shop, the totals and the cost per bill.
These are the real numbers for the budget sheet ("Cost per bill") and the Week 4 finance plan. See server/ops.py.

## Tests
`counter/tests/test_counter.py`, with Ali's test database (`py -m pytest counter/tests`, needs PostgreSQL;
in GitHub Actions it runs on every push).
