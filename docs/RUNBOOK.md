# ShopPilot restart guide (runbook)

Owner: Ali Khan (WBS Week 6, "Demo and release"). For anyone in the team who has to get ShopPilot working
again: after a crash, with a new database, on a new laptop, or on demo day.
Each case says **what you see**, then **what to do**, step by step. Never paste a password or token in a chat or an issue.

---

## 0. The one-minute check (always start here)

Open these two addresses in a browser (`<server>` = the test server, e.g. `https://shoppilot-test.azurewebsites.net`):

| Address | Healthy answer | Not healthy |
|---|---|---|
| `<server>/health` | `"status": "ok"`, `"version"` = the newest commit on `main`, `"parts": {"bot": "on at /bot/webhook", "backend": "on at /api/v1"}` | No answer: case A. A part says `off, missing ...`: case B |
| `<server>/api/v1/health` | `{"status": "ok", "database": "ok", ...}` | `"database": "unreachable"`: case C |

The newest commit on `main` is shown on the GitHub repo page, next to the latest commit message.

---

## 1. What runs where

| Piece | Where | Owner | How it gets there |
|---|---|---|---|
| Code | GitHub, branch `main` | Sarab (repo owner) | Pull requests, merged by Sarab |
| Server (bot + backend + PDF in one app) | Azure Web App (Linux container) | Hannan | `.github/workflows/test-and-deploy.yml`: on every push to `main`: tests, Docker image `ghcr.io/sarab-rehman-1918/shoppilot:<commit>`, deploy, then waits until `/health` shows that commit |
| Database | Azure PostgreSQL 16 (with `PG_TRGM` allowed) | Hannan (server), Ali (tables) | Tables come from **migrations**. Both servers run them by themselves when a new version starts (`MIGRATE_ON_START=1`, case E). Going back to an older version does **not** undo them |
| WhatsApp | Meta app, webhook `<server>/bot/webhook` | Sarab | Settings in Meta + App Settings |
| Timers | `.github/workflows/backend-jobs.yml` | Ali | Every 15 min `expire-bills`, Sunday 8 pm `weekly-summary`, by hand `reset-demo` |
| Tests | `test-and-deploy.yml` (Tests) and `backend-tests.yml` (backend with PostgreSQL) | Hannan, Ali | Every push and pull request |
| Dashboard | Shahwaiz's React app | Shahwaiz | Its address must be in `CORS_ORIGINS` |

## 2. Every setting (names only; the values are private)

**Azure: Web App → Settings → Environment variables → App settings.** Saving them restarts the app.

| Name | What it is | Without it |
|---|---|---|
| `WEBSITES_PORT` | `8000` | The app does not start |
| `DATABASE_URL` | `postgresql+psycopg://USER:PASSWORD@SERVER.postgres.database.azure.com:5432/DBNAME?sslmode=require` | `"backend": "off, missing DATABASE_URL"` |
| `JWT_SECRET` | Long random text that signs logins | Backend off. **Changing it logs everyone out** (they just log in again) |
| `CORS_ORIGINS` | The dashboard's address(es), comma separated | The dashboard cannot call the API |
| `DEMO_PASSWORD` | Password of the demo logins (used by reset-demo) | Demo password is `demo-password` |
| `JOBS_SECRET` | Long random text, same as the GitHub secret | Timers are skipped; `/api/v1/jobs/...` does not exist |
| `WA_VERIFY_TOKEN`, `WA_APP_SECRET`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID` | WhatsApp (Sarab) | `"bot": "off, missing ..."`; no weekly summary is sent |

**GitHub: repo → Settings → Secrets and variables → Actions** (only Sarab, the repo owner, can change these):

| Name | Kind | Used by |
|---|---|---|
| `AZURE_WEBAPP_PUBLISH_PROFILE` | Secret | Deploy (Hannan's workflow) |
| `AZURE_WEBAPP_NAME` | Variable | Deploy; while it is empty, nothing is deployed |
| `SERVER_URL` | Secret | Timers: the server address, no `/` at the end |
| `JOBS_SECRET` | Secret | Timers: the same text as the App Setting |

Make a long random text with: `python -c "import secrets; print(secrets.token_urlsafe(48))"`

---

## 3. Restart cases

### A. The server does not answer at all
1. Azure portal → the web app → **Overview** → **Restart**. Wait 2 minutes, then open `/health` again.
2. Still nothing: web app → **Log stream**. The last lines say why the container stops (often a missing App Setting or a library).
3. It broke after the last push: GitHub → **Actions** → **Test and deploy** → open the **last green run before it** → **Re-run all jobs**.
   That puts that older, working version back. Then fix the bug in a new pull request.
   This puts back only the **code**: a database update from the newer version stays (case E).

### B. `/health` says a part is `off, missing ...`
Add the named App Setting (section 2), click **Apply**, wait 1–2 minutes. `/health` names exactly what is missing.

### C. `/api/v1/health` says `"database": "unreachable"`
1. Azure portal → the PostgreSQL server → **Overview**. If it says **Stopped**, click **Start** and wait.
2. **Networking**: the web app must be allowed (*Allow public access from any Azure service*). Your laptop needs **its own IP** added only when you run commands from it (case D).
3. Password changed? Update `DATABASE_URL` (App Setting) to match.

### D. A new, empty database (or the test database must start again)
On your laptop, in the repo:
1. In your private `.env` (repo root) set `DATABASE_URL` to the Azure database (with `?sslmode=require`).
2. Ask Hannan to add your laptop's IP to the database's **Networking** list.
3. Then:
   ```
   .venv\Scripts\activate
   cd backend
   python -m alembic upgrade head
   python -m app.reset_demo --yes
   cd ..
   ```
4. Put `DATABASE_URL` back to your local database afterwards, so you never test on the online one by mistake.

### E. A merged pull request has a new migration (e.g. `0005_...`)
Nothing to do by hand. Both web apps have the App Setting `MIGRATE_ON_START=1`, so when a new version starts,
`server/start.sh` first runs `alembic upgrade head`:
- **Test server:** as soon as the pull request is merged and deployed.
- **Production server:** at the next release tag (`server/PRODUCTION.md`).

To check that it ran: web app → **Log stream** (or download the logs) shows
`MIGRATE_ON_START=1: updating the database tables` and then `Running upgrade 0004 -> 0005`.
If the migration fails, the server does not start, the deploy run turns red, and the Log stream says why.
Fix it in a new pull request.

**Going back to an older version does not undo a database update.** Re-running an older deploy (case A step 3)
or an older release tag changes only the code; the tables stay as the newest migration left them. So migrations
must only **add** things, so that older code still works with them. To really undo one, write a new migration.

A web app without `MIGRATE_ON_START=1` (for example a new one): set it, or run `python -m alembic upgrade head`
in `backend` by hand with `DATABASE_URL` pointing to the online database (case D, steps 1–2).

### F. The bot does not answer on WhatsApp
1. `/health`: is `"bot"` on? If not: case B.
2. Meta app → WhatsApp → **Configuration**: the callback URL must be `<server>/bot/webhook`, and the verify token the same as `WA_VERIFY_TOKEN`.
3. If the access token was a **temporary** one from the Meta developer page, it stops working after a short time:
   Sarab makes a permanent one and updates `WA_ACCESS_TOKEN`.

### G. Invoices stay "sent" after 24 hours, or the timer shows red
GitHub → **Actions** → **Backend jobs** → **Run workflow** → `expire-bills`. A red run means `SERVER_URL` or `JOBS_SECRET` is wrong (section 2).
Without the timer, the API still expires a shop's invoices whenever that shop's bills are opened.

### H. A new laptop, from zero
```
git clone https://github.com/Sarab-Rehman-1918/ShopPilot.git
cd ShopPilot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy backend\.env.example .env           (then fill in your local PostgreSQL password and a JWT_SECRET)
cd backend
python -m alembic upgrade head
python -m app.reset_demo --yes
cd ..
python -m uvicorn server.main:app --reload       (open http://127.0.0.1:8000/health)
python -m pytest                                 (all must pass)
```
Full steps with pictures of what you should see: `backend/README.md`.

### I. Wrong numbers in a shop (stock, khata, a bill)
History is never edited or deleted. Correct it with a **new row**: a stock `adjustment` with a reason, or cancel the bill
(`POST /bills/{id}/cancel`, with `refund_payments` if money goes back) and make a new one. See `backend/BUG_FIXING.md`.

### J. A password or token was pushed to GitHub or posted in a chat
1. **Change it at once** at its source (Azure, Meta, the database), then update the App Setting / GitHub secret.
2. Deleting the file is not enough: the repo is public and keeps its history. Only a new value makes the old one useless.
3. Tell Sarab and Hannan.

---

## 4. Demo day (Shahwaiz: Demo view, Abbas: Demo video, Hannan: Demo dry run)

**The morning of the demo** (the demo invoice to Usman expires 24 hours after a reset):
1. Reset: GitHub → **Actions** → **Backend jobs** → **Run workflow** → `reset-demo` (or case D step 3 from a laptop).
2. Check `/health` and `/api/v1/health` (section 0).
3. Log in to the dashboard as **ABC Traders (DEMO)**: phone `0300-0000001`, the demo password.
4. You should see exactly this (the same after every reset):

   | Customer | Bill | State |
   |---|---|---|
   | Bilal Ahmed (DEMO) | No. 1, Alpha AC-18INV | Confirmed, Rs 100,000 paid in cash, Rs 44,000 still due, delivered |
   | Usman Raza (DEMO) | No number yet, Gamma TV-43Q, Rs 75,200 | Sent, waiting for the customer's Confirm |
   | Sana Iqbal (DEMO) | No number yet, Beta WM-140A + "pedestal pankha", Rs 96,000 so far | Draft, one line flagged for the shopkeeper |

   XYZ Electronics (DEMO) (`0300-0000002`) has products and no bills: it shows that shops never see each other's data.
5. Click paths and videos use **names and bill numbers, never ids**: a reset gives everything new ids.
6. After a rehearsal, reset again, so the real demo starts clean.

---

## 5. Releasing the final version (tag `v1.0.0`), Ali

A **tag** is a fixed name for one exact commit, so everyone can always find "the version we showed".

**Only when all of this is true:**
- every pull request for the demo is merged into `main`;
- on `main`, **Tests** and **Backend tests with PostgreSQL 16** are green, and the deploy is green;
- `/health` shows the newest commit of `main`;
- the online database is at the newest migration (case E: with `MIGRATE_ON_START=1`, a green deploy means it is);
- the demo was reset and checked (section 4).

**Then:**
```
git checkout main
git pull
git log -1 --oneline            (the newest commit; the same as /health "version")
python -m pytest                (all must pass)
git tag -a v1.0.0 -m "ShopPilot v1.0.0: final version for the demo"
git push origin v1.0.0
```
Then on GitHub: **Releases** → **Draft a new release** → choose tag `v1.0.0` → title `ShopPilot v1.0.0` →
paste the notes below (each owner checks their own line) → **Publish release**.

A tag never moves. If something must change after the release, fix it in a new pull request and tag `v1.0.1`.

**Release notes template:**
```
ShopPilot v1.0.0 - WhatsApp billing, stock and khata assistant for electronics shops (Team Apex, UET Lahore)

- WhatsApp bot and messages (Sarab): ...
- AI order reading and voice (Abbas): ...
- PDF bill, test server and deploy (Hannan): ...
- Dashboard (Shahwaiz): ...
- Backend and database (Ali): login, products and stock, customers and WhatsApp consent, draft bills,
  send and confirm (exactly one bill number), khata, payments (cash and screenshots), delivery, reminder links,
  reports, weekly summary, bill cancel, stress test, delete-shop and reset-demo scripts. Migrations 0001-0005.

How to restart everything: docs/RUNBOOK.md. All demo data is invented.
```

---

## 6. Who to ask

| Problem | Ask |
|---|---|
| GitHub settings, secrets, merging | Sarab |
| WhatsApp, Meta app, templates | Sarab |
| Azure web app, database server, deploy, budget | Hannan |
| Backend, migrations, timers, reset-demo, this guide | Ali |
| Dashboard | Shahwaiz |
| Order reading, voice | Abbas |
