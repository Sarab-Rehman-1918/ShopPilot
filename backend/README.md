# backend: Ali Khan

The ShopPilot backend API. It covers my three Week 2 WBS tasks:

| WBS task | What works now |
|---|---|
| **Backend setup and login** | FastAPI project, database built by migrations, owner login with a token, each shop sees only its own data |
| **Products** | List, search, filters, add, edit, CSV upload, stock counts and history, low-stock list, demo catalogue in 2 demo shops |
| **Customers** | Add from the dashboard, from a CSV, or from WhatsApp contact cards (.vcf), with a record of WhatsApp consent |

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
    routers/              one file per group of requests (auth, shop, catalogue, products, customers, health)
    services/csv_import.py   CSV and contact-card uploads
    seed_demo.py          loads the two demo shops
  alembic/                migrations: build the database step by step
  db/sql/                 0001 = all tables and rules, 0002 = categories and WhatsApp prices,
                          0003 = Abbas's 10 small-electronics categories (charger, data cable, wire ...)
  db/demo/                demo data (invented) and the demo catalogue CSVs
  tests/                  49 automatic tests (46 need PostgreSQL; 3 check the server/main.py connection)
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

Bills, payments, khata and reports come in Weeks 3 and 4 (the database already has them).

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
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

You will see `(.venv)` at the start of the line. Do `activate` again every time you open a new terminal.

**Step 3. Make your `.env` file in the repo root:**

```
copy backend\.env.example .env
```

Open `.env` in Notepad: put your postgres password in `DATABASE_URL`, and make a `JWT_SECRET` with
`py -c "import secrets; print(secrets.token_urlsafe(48))"`. Git ignores `.env`, so it is never uploaded.

**Step 4. Build the database and load the demo shops** (alembic runs from inside `backend`):

```
cd backend
py -m alembic upgrade head
py -m app.seed_demo
cd ..
```

You should see `Running upgrade` for 0001, 0002 and 0003, then the demo logins:
ABC Traders `+923000000001`, XYZ Electronics `+923000000002`, password `demo-password`.

**Step 5. Start the whole ShopPilot server** (from the repo root):

```
py -m uvicorn server.main:app --reload
```

Open `http://127.0.0.1:8000/health`: it must show `"backend": "on at /api/v1"`.

**Step 6. Try it in the browser.** Open `http://127.0.0.1:8000/api/v1/docs`.
1. `POST /auth/login` → **Try it out** → `{"phone": "0300-0000001", "password": "demo-password"}` → **Execute**.
2. Copy the `access_token`, click **Authorize** (top right), paste it, click **Authorize**.
3. Try `GET /products` with `search` = `dedh ton`. You get the Alpha AC-18INV.

**Step 7. Run all the automatic tests** (stop the server with Ctrl + C first; repo root):

```
py -m pytest
```

Everything must pass (server tests + backend tests). The backend tests make their own database
(`shoppilot_pytest`) every time, so your demo data is never touched. If your postgres password is not `postgres`:

```
set TEST_ADMIN_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/postgres
py -m pytest
```

Without PostgreSQL (for example in GitHub Actions today) the 46 database tests show as **skipped**, not failed.
To run them on GitHub too, the test job needs a PostgreSQL "service" (Hannan's workflow file).

---

## 4. The online database (Azure, with Hannan)

When Hannan has made the Azure PostgreSQL 16 server (with `PG_TRGM` allowed in `azure.extensions`):

1. Hannan adds **your computer's IP address** to the server's firewall.
2. In your `.env`, change `DATABASE_URL` to the Azure one (example in `.env.example`); keep `?sslmode=require`.
3. In `backend`: `py -m alembic upgrade head` and then `py -m app.seed_demo`.
4. On the test server, Hannan sets `DATABASE_URL`, `JWT_SECRET` and `CORS_ORIGINS` as **App Settings**, not in a file.
   After the next deploy, `/health` shows `"backend": "on at /api/v1"`.

Passwords and `JWT_SECRET` are sent only privately. They never go in GitHub or the WhatsApp group.

## 5. Loading Abbas's electronics catalogue (200 demo items)

Migration 0003 adds the 10 categories it needs. After Abbas's branch is merged (file `docs/catalogue/electronics_catalogue.csv`):

```
cd backend
py -m app.seed_demo --catalogue ..\docs\catalogue\electronics_catalogue.csv
```

It loads into both demo shops and lists every row with a problem (tested: 200 of 200 rows load).
Or check it first with `POST /products/import?dry_run=true`.

## 6. Rules this code keeps (so nobody has to remember them)

- **The shop always comes from the login token**, never from the request. Asking for another shop's product or customer gives 404. Tests prove it.
- **Stock is never typed over.** It changes only through stock movements, so every number has a history. "Not counted" (`null`, `unknown`) is never shown as 0.
- **Money is a number in rupees**, tax included (`150000.0`), never text.
- **Passwords are stored scrambled** (bcrypt). Wrong phone and wrong password give the same answer, so nobody can find out which numbers have accounts.
- **Cost prices are never sent** by the API.
- **Errors always look the same:** `{"error": {"code", "message", "details"}}`; field problems list `details.fields`.
- The database's own rules (from the 69 database tests) are the last line of defence; their errors are turned into clear 409/422 answers.

## 7. Common problems

| You see | Do this |
|---|---|
| `/health` says `"backend": "off, missing JWT_SECRET"` | No `.env` in the repo root, or `JWT_SECRET` is empty (step 3) |
| `No module named 'app'` | Run alembic and seed_demo from inside `backend` (step 4), the server from the repo root (step 5) |
| `password authentication failed` | The password in `DATABASE_URL` is wrong |
| `extension "pg_trgm" is not allow-listed` (Azure) | Hannan must add `PG_TRGM` to `azure.extensions` |
| `The demo shops are already loaded` | Fine: they are only loaded once |
| Tests: 46 skipped | PostgreSQL is not running or `TEST_ADMIN_URL` has the wrong password |
