# backend: Ali Khan

The ShopPilot backend API. It covers my Week 2 to 6 WBS tasks:

| WBS task | What works now |
|---|---|
| **Backend setup and login** | FastAPI project, database built by migrations, owner login with a token, each shop sees only its own data |
| **Products** | List, search, filters, add, edit, CSV upload, stock counts and history, low-stock list, demo catalogue in 2 demo shops |
| **Customers** | Add from the dashboard, from a CSV, or from WhatsApp contact cards (.vcf), with a record of WhatsApp consent |
| **Draft bill** (W3) | A read order becomes a bill for the matched customer, with prices and totals; unknown or unsure items are flagged; unconfirmed invoices expire after 24 hours |
| **Stock and khata** (W3) | The customer's Confirm makes exactly ONE numbered bill, even if tapped twice; stock goes down; the bill is added to the customer's khata |
| **Dashboard data** (W4) | Bill history, khata, daily and weekly sales, top products, who owes money |
| **Bill cancel** (W5) | Cancelling a bill puts stock and khata back exactly as they were, in one transaction |
| **Backend fixes** (W5) | Stress test, delete-shop script, all backend tests run on GitHub with a real database, bug-fixing routine (`BUG_FIXING.md`) |
| **Demo and release** (W6) | `python -m app.reset_demo`: one command resets a clean demo shop; restart guide `docs/RUNBOOK.md` (with the steps to tag `v1.0.0`) |
| **Payments and jobs** (W4) | Cash and screenshot payments (Paid / Not paid), khata payments, delivered, reminder links, weekly WhatsApp summary, invoice expiry timer, 20-bill free trial |

It follows the API list (version 0.4.0, `docs/api/`) and the database design (version 1.3, `docs/database/`).
Every answer has the same fields as the sample files in `docs/api/samples/`.

**All data in this folder is invented demo data** (ABC Traders (DEMO), XYZ Electronics (DEMO)). No real shop's data is here.

## How it joins the server

`server/main.py` (Hannan's) switches the backend on **only when `DATABASE_URL` and `JWT_SECRET` are set**,
and puts it under `/api/v1`. Then `/health` shows `"backend": "on at /api/v1"` and the docs are at `/api/v1/docs`.
Without those two settings the server still starts, and `/health` says `"backend": "off, missing ..."`.

---

## 1. What is inside

```
backend/
  app/                    the API code (Python, FastAPI)
    main.py               create_app(): joins all the parts; server/main.py mounts it at /api/v1
    config.py             reads settings from the .env file in the repo root
    db.py                 the database connection (one transaction per request)
    security.py           password scrambling (bcrypt) and login tokens (JWT)
    deps.py               "who is calling?": reads the token; the shop ALWAYS comes from the token
    errors.py             one error format for everything (section 14.2 of the Word document)
    util.py               small helpers: money as numbers, phone numbers to +92..., paging
    routers/              one file per group of requests (auth, shop, catalogue, products, customers, health,
                          orders, bills, khata)
    services/csv_import.py   CSV and contact-card uploads
    services/billing.py   W3: prices, discounts, units, flags for each bill line; the whole bill answer
    services/reports.py   W4: dashboard numbers (also used by the weekly summary)
    services/weekly_summary.py  W4: weekly WhatsApp summary with Sarab's template
    services/sarab_messages.py  W4: uses the words in Sarab's bot/messages.py (reminder text, rupee format)
    seed_demo.py          loads the two demo shops
    demo_bills.py         W3: 3 example bills in ABC Traders (DEMO), made with the real billing code
    jobs.py               W3/W4: "python -m app.jobs expire-bills" and "weekly-summary [--send]"
    stress_test.py        W5: "python -m app.stress_test --url <server>" (demo shops only)
    delete_shop.py        W5: "python -m app.delete_shop --list / --shop-id N / --confirm <name>"
    reset_demo.py         W6: "python -m app.reset_demo" - one command, a clean demo shop again
  alembic/                migrations: build the database step by step
  db/sql/                 0001 = all tables and rules, 0002 = categories and WhatsApp prices,
                          0003 = Abbas's 10 small-electronics categories (charger, data cable, wire ...)
                          0004 = W5: only the delete-shop script may delete ONE shop's history rows
                          0005 = new prices: the Free plan is a trial of 20 bills, one time
  db/demo/                demo data (invented) and the demo catalogue CSVs
  tests/                  134 automatic tests (129 need PostgreSQL; 5 run anywhere)
  BUG_FIXING.md           W5: how a backend bug is fixed within 24 hours
  .env.example            copy to .env in the REPO ROOT and fill in (never commit .env)
```

The libraries are in the shared `requirements.txt` in the repo root.

## 2. Requests that work (all under `/api/v1`)

| Request | What it does |
|---|---|
| `GET /health` | Server and database are up (no login) |
| `POST /auth/login` | Log in with phone and password; returns a token valid 7 days |
| `GET /auth/me` | Who is logged in, and their shop |
| `GET /shop`, `PATCH /shop` | Shop settings (discounts, invoice hours, tax on bill, input tax, payment details) |
| `GET /categories`, `GET /brands` | Shared lists (categories with spec types) |
| `GET /products` | List with `search`, `category_id`, `brand_id`, `stock_status=low,out`, `is_active`, `page`, `page_size` |
| `GET /products/{id}` | One product with warranty and aliases |
| `POST /products` | Add a product (unit and warranty picked by themselves when possible) |
| `PATCH /products/{id}` | Edit a product; old price kept in the price history; stock cannot be typed here |
| `POST /products/import` | CSV upload (`dry_run=true` only checks) |
| `GET/POST /products/{id}/stock-movements` | Stock history; opening count, purchase, damaged, purchase return, adjustment |
| `GET /alerts/low-stock` | Low, out of stock, and never counted |
| `GET /customers`, `POST /customers` | List (with balance and consent) and add (consent optional) |
| `GET/PATCH /customers/{id}` | One customer; edit |
| `POST /customers/import` | CSV or .vcf contact cards (`dry_run`, `consent=true` for contact cards) |
| `POST /customers/{id}/consents` | Customer agreed, or replied STOP |

**Week 3 (Draft bill, Stock and khata):**

| Request | What it does |
|---|---|
| `POST /orders` | Save an incoming order (text, voice transcript, counter). A repeated WhatsApp message id gives 409 `duplicate_message` |
| `POST /orders/{id}/draft-bill` | Matched items -> draft bill with prices, discounts, tax and totals; unknown/unsure lines flagged |
| `GET /bills` | Bill list (filters: `status`, `payment_status`, `delivered`, `customer_id`, `from`, `to`, `search`, paging) |
| `GET /bills/{id}` | One bill with lines, payments and shop header (everything the PDF needs) |
| `PATCH /bills/{id}` | Replace the lines (the shopkeeper picks products), `customer_change_request` (two at most), `show_tax`, `customer_id` |
| `POST /bills/{id}/send` | Ready to send: checks customer, phone, consent and lines; restarts the 24-hour clock; copies payment details |
| `POST /bills/{id}/confirm` | Exactly one bill number, stock out, khata debit, in one transaction; a second tap gives `already_confirmed: true` |
| `GET /customers/{id}/khata` | The khata with running balance (`from`, `to` dates) |
| `GET /bills/{id}/pdf` | The invoice PDF, made by Hannan's `pdf/` part when it is on the server (503 `pdf_not_ready` before that) |

**Week 4 (Dashboard data, Payments and jobs):**

| Request | What it does |
|---|---|
| `POST /bills/{id}/payments` | Cash: `{"amount", "method"}` -> confirmed now, khata credit. Screenshot: `{"method", "proof_media_id"}` -> the full amount due, waits for Paid; if the bill is still `sent` it counts as Confirm (`confirmed_by_screenshot: true`). The same screenshot twice = the same payment |
| `POST /payments/{id}/check` | `{"result": "paid"}` or `{"result": "not_paid"}`. Paid -> khata credit. The same button twice changes nothing |
| `POST /customers/{id}/payments` | Money towards the khata with no bill |
| `POST /bills/{id}/deliver` | Mark a confirmed bill delivered (only once) |
| `GET /customers/{id}/reminder-link` | wa.me link with Sarab's reminder text (free: the shopkeeper sends it himself) |
| `GET /reports/summary?period=` (today, week or month) | Bills, sales, discount, money received, total unpaid, screenshots to check, stock alerts |
| `GET /reports/sales-by-day?from=&to=` | One row per day (also days with no sale); empty = last 7 days |
| `GET /reports/top-products?from=&to=&limit=` | Best sellers, biggest first |
| `GET /reports/unpaid` | Customers who owe money, biggest first, with their oldest unpaid bill |
| `POST /jobs/{name}` | For the timer only: `expire-bills`, `weekly-summary`. Needs header `X-Jobs-Secret` |

**Week 5 (Bill cancel):**

| Request | What it does |
|---|---|
| `POST /bills/{id}/cancel` | `{"reason": "...", "refund_payments": false}`. Stock back, khata back, in one transaction. Waiting screenshots are rejected. `refund_payments: true` also gives paid money back, so the khata is exactly as before the bill. Cancelling twice changes nothing |

---

## 3. Run it on your own computer (Windows), step by step

You need **Python 3.11 or newer**, **PostgreSQL 16**, and this repo on your computer (`git clone`).
Every command below starts in the **repo root**: the folder with `server`, `bot` and `backend` inside.

**Step 1. Make an empty database.** Open **SQL Shell (psql)**, press Enter four times, type your postgres password, then:

```
CREATE DATABASE shoppilot_dev;
\q
```

**Step 2. Make a private Python space and install the libraries** (in the repo root):

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

You will see `(.venv)` at the start of the line. Do `activate` again every time you open a new terminal.

**Step 3. Make your `.env` file in the repo root:**

```
copy backend\.env.example .env
```

Open `.env` in Notepad: put your postgres password in `DATABASE_URL`, and make a `JWT_SECRET` with
`python -c "import secrets; print(secrets.token_urlsafe(48))"`. Git ignores `.env`, so it is never uploaded.

**Step 4. Build the database and load the demo shops** (alembic runs from inside `backend`):

```
cd backend
python -m alembic upgrade head
python -m app.seed_demo
cd ..
```

You should see `Running upgrade` for 0001, 0002, 0003, 0004 and 0005, then the demo logins (for example bills, also run `python -m app.demo_bills`):
ABC Traders `+923000000001`, XYZ Electronics `+923000000002`, password `demo-password`.

**Step 5. Start the whole ShopPilot server** (from the repo root):

```
python -m uvicorn server.main:app --reload
```

Open `http://127.0.0.1:8000/health`: it must show `"backend": "on at /api/v1"`.

**Step 6. Try it in the browser.** Open `http://127.0.0.1:8000/api/v1/docs`.
1. `POST /auth/login` → **Try it out** → `{"phone": "0300-0000001", "password": "demo-password"}` → **Execute**.
2. Copy the `access_token`, click **Authorize** (top right), paste it, click **Authorize**.
3. Try `GET /products` with `search` = `dedh ton`. You get the Alpha AC-18INV.

**Step 7. Run all the automatic tests** (stop the server with Ctrl + C first; repo root):

```
python -m pytest
```

Everything must pass (server tests + backend tests). The backend tests make their own database
(`shoppilot_pytest`) every time, so your demo data is never touched. If your postgres password is not `postgres`:

```
set TEST_ADMIN_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/postgres
python -m pytest
```

Without PostgreSQL the 122 database tests show as **skipped** on your computer. On GitHub, `backend-tests.yml` runs them with a real database.
To run them on GitHub too, the test job needs a PostgreSQL "service" (Hannan's workflow file).

---

## 4. The online database (Azure, with Hannan)

When Hannan has made the Azure PostgreSQL 16 server (with `PG_TRGM` allowed in `azure.extensions`):

1. Hannan adds **your computer's IP address** to the server's firewall.
2. In your `.env`, change `DATABASE_URL` to the Azure one (example in `.env.example`); keep `?sslmode=require`.
3. In `backend`: `python -m alembic upgrade head` and then `python -m app.seed_demo`.
4. On the test server, Hannan sets `DATABASE_URL`, `JWT_SECRET` and `CORS_ORIGINS` as **App Settings**, not in a file.
   After the next deploy, `/health` shows `"backend": "on at /api/v1"`.

Passwords and `JWT_SECRET` are sent only privately. They never go in GitHub or the WhatsApp group.

## 5a. The appliance catalogue in the demo shops (514 items, loaded automatically)

`db/demo/demo_catalogue_appliances.csv`: real brands, models and specs (Dawlance, Super Asia, TCL, Gree, EcoStar:
ACs, fridges, washing machines, LED TVs, geysers, microwaves and more). `seed_demo` and `reset_demo` load it into
**both** demo shops, also from GitHub (Actions -> Backend jobs -> reset-demo).
- Prices are the companies' retail prices, rounded and marked **DEMO**. Wholesale prices and stock are **invented**.
- It holds nothing from any shop's own records: no bills, invoices, dealer prices, price-list dates or sources.
  `test_appliance_catalogue_holds_nothing_from_a_real_shop` checks this every time the tests run.
- Blank stock = not counted yet, which is different from 0. Same model in two colours at two prices = two products,
  told apart by `variant`.

## 5. Loading Abbas's electronics catalogue (200 demo items)

Migration 0003 adds the 10 categories it needs. After Abbas's branch is merged (file `docs/catalogue/electronics_catalogue.csv`):

```
cd backend
python -m app.seed_demo --catalogue ..\docs\catalogue\electronics_catalogue.csv
```

It loads into both demo shops and lists every row with a problem (tested: 200 of 200 rows load).
Or check it first with `POST /products/import?dry_run=true`.

## 6. Week 3: how a bill works

```
Order (POST /orders) -> Draft bill (POST /orders/{id}/draft-bill) -> shopkeeper fixes flagged lines (PATCH)
   -> Send (POST /bills/{id}/send; 24-hour clock starts) -> customer taps Confirm (POST /bills/{id}/confirm)
   -> bill number + stock down + khata debit, all in ONE database transaction
   (not confirmed in 24 hours -> "expired")
```

**Price rules (never mixed up):**
- `retail_price` = the company's printed price (MRP), copied from the product.
- `unit_price` (the rate) = the retail price; for a **shop customer** (dealer) it is the product's **wholesale price** if the product has one, and the dealer discount is taken off that price too (decided 14 Dec 2026). Example: retail 10,000, wholesale 9,000, dealer 7% -> **Rs 8,370**.
- `discount_pct` = the customer's own discount, else the shop default for the customer type (walk-in = regular). The shopkeeper can change it with PATCH.
- Tax is **inside** the price; the database works out `tax_amount` and the totals, so they always add up.

**Flags (`needs_review: true`) — the bill cannot be sent or confirmed until the shopkeeper fixes them:**
- no product matched (`product_id: null`), price 0;
- the Product matcher said `needs_review`, or (if it did not say) `match_confidence` below **0.7**;
- the customer's unit cannot be converted exactly (e.g. "1 dabba" of something sold by the piece).
  "2 darjan" of something sold by the piece becomes **24 pieces** (dozen x 12, pair x 2).

**Exactly one bill number:** the API locks the bill row, then the database function `confirm_bill` locks it again,
gives the next number, writes one `sale` stock movement per goods line and one khata debit. Two taps at the
same moment wait for each other; the second gets the same number with `already_confirmed: true`.
Tested by holding the lock while two taps arrive.

**Expiry:** `python -m app.jobs expire-bills` marks every shop's sent invoices whose time is over as expired.
The API also does it for a shop whenever its bills are read, sent or confirmed, so a late timer never shows a wrong status.

**Example bills:** after `python -m app.seed_demo`, run `python -m app.demo_bills` (inside `backend`) for one
confirmed, one sent and one draft bill in ABC Traders (DEMO). The automatic tests never run it.

## 7. Week 4: money, delivery, reports and jobs

**How money changes the khata** (the database does it, so it can never be forgotten):
- Confirmed bill -> **debit** (customer owes more). Confirmed payment -> **credit** (customer owes less).
- A screenshot waits as `pending_check` and changes nothing until the shopkeeper taps **Paid**. **Not paid** -> `rejected`.
- Cash for a bill cannot be more than the amount due (extra money = a khata payment). If cash came in after a
  screenshot, Paid is refused with `more_than_due` so the bill is never paid twice.

**Reports** count a sale on the day the bill was **confirmed** (cancelled bills are not sales) and money on the day the
payment was **confirmed**, in Pakistan time. "week" = the last 7 days up to today.

**Free trial, 20 bills one time:** for plan `free` the database counts ALL the shop's confirmed bills. Bill 21 is refused with
`bill_limit_reached`, both on Confirm and on a screenshot-Confirm.

**Timer (GitHub Actions):** `.github/workflows/backend-jobs.yml` calls the test server every 15 minutes
(`expire-bills`) and on Sunday at 8 pm Pakistan time (`weekly-summary`). To switch it on (Hannan):
1. Make a long random text: `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Azure App Settings: `JOBS_SECRET` = that text (for sending also `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, like the bot).
3. GitHub repo -> Settings -> Secrets and variables -> Actions: `SERVER_URL` (e.g. `https://<test server>.azurewebsites.net`)
   and `JOBS_SECRET` (the same text). Until then each run prints "skipped".

**Weekly summary:** fills Sarab's template `weekly_summary` in order (shop, week dates, bills, sales, money received,
unpaid). Only shops with the summary switched on, to the shop owner, at most once in 6 days. Without the WhatsApp
settings nothing is sent (dry run). Try it: `python -m app.jobs weekly-summary` (inside `backend`).

## 8. Week 5: cancel, stress test, delete-shop, tests on GitHub

**Cancel, step by step (one transaction):** confirmed bill -> one `sale_cancel` stock movement for each `sale`
movement (same quantity, back in), one `sale_cancel` khata **credit** equal to the bill's `sale` **debit**
(database function `cancel_bill`). Screenshots still waiting -> `rejected`. Money already received stays as the customer's
credit, unless `refund_payments: true` -> each payment `reversed` -> `payment_reversal` **debit**.
Nothing is deleted or edited: every reversal is a new row, and the audit log records who cancelled and why.
The bill number stays used (numbers are never given twice).

**Stress test:** `python -m app.stress_test --url http://127.0.0.1:8000 --bills 40 --workers 8` (inside `backend`,
server running). Many orders and **every Confirm tapped twice at the same moment**, then it checks: one number per bill,
no number twice, no gaps, stock down exactly, khata exactly right, repeated WhatsApp message refused, no server errors,
and the answer times. It refuses a real shop. The automatic test runs it with 30 bills.

**Delete a shop:** `python -m app.delete_shop --list`, then `--shop-id <id>` (dry run: only counts), then
`--confirm "<exact name>"`. One transaction; other shops and shared lists are never touched. History stays protected for
everyone else (migration 0004 allows deleting only the rows of the shop being deleted, only inside that script).

**Tests on GitHub with a real database:** `.github/workflows/backend-tests.yml` starts PostgreSQL 16 and runs all
backend tests on every push and pull request (Hannan's `test-and-deploy.yml` is unchanged; it still skips them).

**Bugs during the trial:** follow `BUG_FIXING.md` (failing test first, fix, all tests, `Fixes #N` pull request).

## 9. Week 6: a clean demo in one command, and the release

**Reset the demo:** `python -m app.reset_demo` (inside `backend`; it asks you to type RESET, or add `--yes`).
In ONE transaction it deletes every demo shop (`is_demo = true`) with the Week 5 delete-shop script, loads the demo
shops again and makes the 3 demo bills with the real billing code. Real shops are never touched. If anything fails,
nothing changes (tested by making it fail halfway). Options: `--catalogue <csv>` (e.g. Abbas's 200 items),
`--no-bills`. On the test server: GitHub -> Actions -> Backend jobs -> Run workflow -> `reset-demo`.
The demo is the same after every reset, except the ids: click paths and videos must use names and bill numbers.

**Restart guide:** `docs/RUNBOOK.md` for the whole team: the one-minute check, what runs where, every setting by
name, ten restart cases (server down, part off, database, migrations, WhatsApp, timers, new laptop, wrong numbers,
a leaked secret), the demo-day checklist, and the steps to tag the final version `v1.0.0`.
A test checks that the demo table in the guide matches the real demo.

## 10. For teammates: how to connect to Weeks 3 to 6

| Who | What to call | Notes |
|---|---|---|
| **Sarab** (Order to customer, W3) | `POST /orders` -> `POST /orders/{id}/draft-bill` -> `POST /bills/{id}/send` -> PDF from `GET /bills/{id}/pdf` -> on the customer's Confirm button: `POST /bills/{id}/confirm` | Send refuses with 409 and a code: `customer_missing`, `customer_no_phone`, `consent_missing`, `lines_need_review`, `bill_not_sendable`. Confirm: `bill_expired`, `bill_not_confirmable`, `lines_need_review`, `bill_limit_reached`. Calling Confirm twice is safe. |
| **Abbas** (Product matcher, Customer finder, W3) | `POST /orders` (may include `parsed` = your ParsedMessage) and `POST /orders/{id}/draft-bill` | `items` may be your **MatchedItem** exactly (`{"item": {...}, "product_id", "match_confidence", "needs_review"}`) or the API list shape. Your `needs_review` wins. `unit` "dozen" becomes pieces. `customer_id` = the Customer finder's answer (empty = walk-in; set later with PATCH `customer_id`). |
| **Hannan** (PDF bill) | `GET /bills/{id}` and `GET /shop` give exactly the shapes your `make_invoice_pdf(bill, shop)` takes; `GET /bills/{id}/pdf` calls it | Tested with your `hannan/pdf-bill` branch merged: real PDFs for confirmed, sent and draft bills. Merging both branches: in `requirements.txt` and `pytest.ini` **keep both sides** (`testpaths = server/tests backend/tests pdf/tests`). |
| **Shahwaiz** (Orders board, Customers and khata) | `GET /bills`, `GET /bills/{id}`, `GET /customers/{id}/khata` | Same fields as the samples in `docs/api/samples/` (tests check it). Load example bills with `python -m app.demo_bills`. |
| **Sarab** (Payment check, Confirm and change, W4) | Screenshot: `POST /bills/{id}/payments` with `method` + `proof_media_id`; buttons: `POST /payments/{id}/check`; Change: `PATCH /bills/{id}` with `customer_change_request: true` | Codes: `already_paid`, `bill_expired`, `bill_not_confirmed`, `bill_limit_reached`, `screenshot_used`, `already_checked`, `more_than_due`, `change_limit_reached`. Reminder text and weekly summary use your `bot/messages.py`. |
| **Shahwaiz** (Sales reports, Live data switch, W4) | `GET /reports/summary`, `/reports/sales-by-day`, `/reports/top-products`, `/reports/unpaid`; cash: `POST /bills/{id}/payments`; `POST /customers/{id}/payments`; `POST /bills/{id}/deliver`; `GET /customers/{id}/reminder-link` | Same fields as the samples. |
| **Shahwaiz, Sarab** (cancel, W5) | `POST /bills/{id}/cancel` with `reason` (and `refund_payments` if money goes back) | Answers the whole bill with `status: cancelled`. A screenshot on a cancelled bill can no longer be marked Paid (`already_checked` / `bill_cancelled`). |
| **Shahwaiz, Abbas, Hannan** (Demo view, Demo video, Demo dry run, W6) | `python -m app.reset_demo --yes` or Actions -> Backend jobs -> `reset-demo` | Same demo every time: see `docs/RUNBOOK.md` section 4 for exactly what the dashboard shows. |
| **Abbas** (Chat commands, W4) | "Ali ka khata": `GET /customers/{id}/khata`; "Type-C cable ka stock": `GET /products?search=`; "Ali ka order deliver": `POST /bills/{id}/deliver` | Deliver answers `bill_not_confirmed` or `already_delivered` when it cannot. |

Additions to the API list v0.4.0 (all optional, nothing removed): `POST /orders` also takes `from_phone` and
`parsed`; `PATCH /bills/{id}` also takes `customer_id`.

## 11. Rules this code keeps (so nobody has to remember them)

- **The shop always comes from the login token**, never from the request. Asking for another shop's product or customer gives 404. Tests prove it.
- **Stock is never typed over.** It changes only through stock movements, so every number has a history. "Not counted" (`null`, `unknown`) is never shown as 0.
- **Money is a number in rupees**, tax included (`150000.0`), never text.
- **Passwords are stored scrambled** (bcrypt). Wrong phone and wrong password give the same answer, so nobody can find out which numbers have accounts.
- **Cost prices are never sent** by the API.
- **Errors always look the same:** `{"error": {"code", "message", "details"}}`; field problems list `details.fields`.
- The database's own rules (from the 69 database tests) are the last line of defence; their errors are turned into clear 409/422 answers.

## 12. Common problems

| You see | Do this |
|---|---|
| `/health` says `"backend": "off, missing JWT_SECRET"` | No `.env` in the repo root, or `JWT_SECRET` is empty (step 3) |
| `No module named 'app'` | Run alembic and seed_demo from inside `backend` (step 4), the server from the repo root (step 5) |
| `password authentication failed` | The password in `DATABASE_URL` is wrong |
| `extension "pg_trgm" is not allow-listed` (Azure) | Hannan must add `PG_TRGM` to `azure.extensions` |
| `The demo shops are already loaded` | Fine: they are only loaded once |
| `reset_demo`: `NOT RESET (...)` | Read the reason; nothing was changed. Often a wrong `--catalogue` path |
| Tests: 122 skipped | PostgreSQL is not running or `TEST_ADMIN_URL` has the wrong password |
| Stress test: `is a REAL shop` | It only runs on demo shops; log in with a demo shop's phone (`--phone`) |
| `delete_shop`: `NOT DELETED: The name does not match` | Type the name exactly as `--list` shows it, in quotes |
| `POST /jobs/...` gives 404 | `JOBS_SECRET` is not set on the server (switched off on purpose) |
| Weekly summary says `dry_run` | `WA_ACCESS_TOKEN` / `WA_PHONE_NUMBER_ID` not set, or not run with `--send`: nothing was sent |
| `GET /bills/{id}/pdf` gives 503 `pdf_not_ready` | Hannan's `pdf/` part is not merged yet (or WeasyPrint is not installed): normal until then |
