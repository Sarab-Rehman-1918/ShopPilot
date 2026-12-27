# Production server
Owner: Abdul Hannan (WBS Week 3, "Production server").
"Set up the real server and database on the domain, with nightly backups. A release goes live with one command."

The production server is where the live WhatsApp number will point from launch (WBS Week 5).

**Status (25 Dec 2026):** set up, sections 1 to 6 done. Release `v0.5.0` is live at
`https://shoppilot-prod-dvh6feeycbegdygg.uaenorth-01.azurewebsites.net`, and the nightly backup works.
The bot there is off until the live number is connected on launch day.
It runs the **same Docker image** as the test server, but:

| | Test server | Production server |
|---|---|---|
| Gets a new version | on every push to `main` | only when someone pushes a **release tag** (`v0.5.0`) |
| Database | `shoppilot` (demo shops only, made by Ali) | `shoppilot_prod` (real shops) with its own login |
| Database tables updated | by itself on start (`MIGRATE_ON_START=1`), so at every merge to `main` | by itself on start (`MIGRATE_ON_START=1`), so at every release tag |
| Backups | Azure's automatic ones | Azure's automatic ones **and** a nightly copy in separate storage |
| `/health` | `version` | `version` and `release` |

## What it costs
Almost nothing extra, because it shares what we already pay for:

| Piece | Where | Extra cost |
|---|---|---|
| Web app `shoppilot-prod` | the **same** App Service plan as the test server (`shoppilot-plan`, B1); one plan can run several apps | none |
| Database `shoppilot_prod` | the **same** PostgreSQL server (`shoppilot-db`); the free 750 hours cover one server, not one database | none |
| Nightly copies | a small Storage account in its own resource group | a few rupees a month |
| Domain | Sarab ("Domain and SIM") | the domain itself |

The trade-off: test and production share one database server and one plan, so a very heavy test could slow
production down. That is fine for the trial; a second database server would cost about USD 13 a month.

---

## Setting it up (Hannan, in the Azure portal, about 45 minutes)

Never paste a password, key or publish profile into the team group, an issue or a file in the repo.

### 1. The production database
1. Portal → top bar → **Cloud Shell** (the `>_` icon) → **Bash**. It runs inside Azure, so the database's
   *Allow public access from any Azure service* setting lets it in.
2. Connect as the admin (it asks for the admin password):
   ```
   psql "host=shoppilot-db.postgres.database.azure.com port=5432 dbname=postgres user=shoppilot_admin sslmode=require"
   ```
3. Make the production login and database. `\password` asks for the new password, so it is not saved in the
   shell history. Use a long new one and keep it in your password manager:
   ```
   CREATE ROLE shoppilot_prod LOGIN;
   \password shoppilot_prod
   GRANT shoppilot_prod TO shoppilot_admin;
   CREATE DATABASE shoppilot_prod OWNER shoppilot_prod;
   \c shoppilot_prod
   ALTER SCHEMA public OWNER TO shoppilot_prod;
   GRANT ALL ON SCHEMA public TO shoppilot_prod;
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   \q
   ```
   Use only letters and numbers in the password: `@ / : #` break the address in `DATABASE_URL`.
   On Azure the new database's `public` schema is not the new login's, so without the two `public` lines the
   first start stops with *permission denied for schema public* (found 25 Dec 2026).
   The app uses the `shoppilot_prod` login, which owns only this database, not the admin login.
   Careful: the database called just `shoppilot` is the **test** server's, with demo shops. Never put real shops in it.

### 2. Storage for the nightly copies
It goes in its **own** resource group, so deleting the main group by mistake can never delete the backups.
1. **Resource groups → Create**: `shoppilot-backups`, region **UAE North**.
   Then **Locks → Add**: name `no-delete`, type **Delete**.
2. **Storage accounts → Create**: resource group `shoppilot-backups`; name e.g. `shoppilotbackup` plus a few
   digits; region **UAE North**; Performance **Standard**; Redundancy **LRS**. Keep *Allow anonymous access* **off**.
3. In the new account: **Containers → + Container**: name `backups`, access **Private**.
4. **Lifecycle management → Add a rule**: "delete after 30 days": blobs, *Last modified more than 30 days ago*
   → *Delete the blob*. This keeps 30 nights of copies.
5. Open the `backups` container → **Shared access tokens**:
   Permissions **only Create and Write**, expiry **31 Dec 2027**, HTTPS only → **Generate** → copy the
   **Blob SAS URL**. This is `BACKUP_SAS_URL` below. Write-only: the server can add a copy, but nobody holding
   this address can read or delete one. Put the expiry date in your calendar.

### 3. The production web app
1. **Create → Web App**, the same way as the test server (server/README.md), with:
   name `shoppilot-prod`, resource group `shoppilot`, **Container**, Linux, **UAE North**,
   pricing plan: pick the existing **`shoppilot-plan`** (no new plan).
   Database tab: no new database. Container tab: **Other container registries**, access **Public**, registry
   `https://ghcr.io`, image and tag `sarab-rehman-1918/shoppilot:latest`. Monitor tab: Application Insights **No**.
2. **Deployment → Deployment Center → Containers** → the `main` container → **Port `8000`** → Save.
   The newer Azure container set-up reads the port from here and ignores `WEBSITES_PORT`: with the default 80
   the site never answers, Azure restarts it every few minutes and `/health` gives 503 (found 25 Dec 2026).
3. **Settings → Configuration → General settings**: **HTTPS Only: On**, **Always on: On**,
   **SCM Basic Auth Publishing: On** (needed for the publish profile, as on the test server). Save.
4. **Settings → Environment variables → App settings** (values are private):

   | Name | Value |
   |---|---|
   | `WEBSITES_PORT` | `8000` |
   | `DATABASE_URL` | `postgresql+psycopg://shoppilot_prod:PASSWORD@shoppilot-db.postgres.database.azure.com:5432/shoppilot_prod?sslmode=require` |
   | `JWT_SECRET` | a **new** long random text, not the test server's |
   | `JOBS_SECRET` | another new long random text |
   | `MIGRATE_ON_START` | `1` |
   | `BACKUP_SAS_URL` | the Blob SAS URL from step 2.5 |
   | `CORS_ORIGINS` | the dashboard's production address (ask Shahwaiz) |
   | `WA_...` | the live number's settings, added by Sarab at launch (Week 5) |

   Make each random text with: `py -c "import secrets; print(secrets.token_urlsafe(48))"`
5. **Overview → Download publish profile**. Send it to Sarab **privately**, then delete your copy.

   If it does not start: **Development Tools → Advanced Tools → Go → Browse Log Files** → the newest
   `..._default_docker.log` (not the `scm` one) shows the server's own error.

### 4. GitHub (Sarab: repo → Settings → Secrets and variables → Actions)
| Name | Kind | Value |
|---|---|---|
| `AZURE_PROD_WEBAPP_NAME` | Variable | `shoppilot-prod` |
| `AZURE_PROD_PUBLISH_PROFILE` | Secret | the publish profile file's contents |
| `PROD_SERVER_URL` | Variable | the web app's address (later the domain), no `/` at the end |
| `PROD_JOBS_SECRET` | Secret | the same text as `JOBS_SECRET` in step 3 |

Put the two **Variables** on the *Variables* tab, not the *Secrets* tab: the release job reads
`vars.AZURE_PROD_WEBAPP_NAME`, and when it is a secret the job is **skipped** without an error (found 25 Dec 2026).
After fixing it, open the tag's run in Actions → **Re-run all jobs**.

Optional, and recommended: **Settings → Environments → production → Required reviewers**: Sarab and Hannan.
Then every release waits for one of you to click **Approve** before it goes live.

### 5. The first release
After the pull request with this file is merged:
```
git fetch origin
git tag v0.5.0 origin/main
git push origin v0.5.0
```
GitHub → **Actions** → **Test and deploy** shows a run with **Release to production server**. When it is green,
`<production>/health` shows `"release": "v0.5.0"` and `"backend": "on at /api/v1"`, and
`<production>/api/v1/health` shows `"database": "ok"`. The first start made all the tables (empty: no shops yet).

### 6. Check the backup works
GitHub → **Actions** → **Nightly backup** → **Run workflow**. When it is green, Storage account → Containers →
`backups` → `shoppilot_prod/` holds a file named like `2026-12-20_0312.dump`. After that it runs by itself every night at 3 am.

### 7. The domain (when Sarab has it)
Web app `shoppilot-prod` → **Custom domains → + Add custom domain** → provider *All other domain services* →
TLS certificate **App Service Managed Certificate** (free) → type a subdomain such as `app.<our domain>` →
Azure shows a **CNAME** and a **TXT** record → Sarab adds both at the domain seller → **Validate** → **Add**.
Then change `PROD_SERVER_URL` to `https://app.<our domain>`; Sarab puts that address in Meta at launch.

---

## Launch day (WBS Week 5: "Deploy to the real server, load the electronics catalogue, connect the live number and pass one live bill")

### Ready to launch? All of these must be true
- [ ] Sections 1 to 6 above are done, and the restore check (below) worked once.
- [ ] The Full test passed on the test server: `py fulltest/run_full_test.py --base <test server>/api/v1 --yes`
      (50 of 50), and the same orders sent from the test phones once the bot and the parser are on it.
- [ ] No open P0 bug: `py fulltest/bug_board.py`.
- [ ] The bug labels exist (fulltest/BUGS.md, "Set up once").
- [ ] The pilot shop owner has agreed, and we know their name, phone and plan.

### 1. Release
```
git fetch origin && git tag v0.5.0 origin/main && git push origin v0.5.0
```
When Actions is green:
```
py server/launch_check.py https://<production> --release v0.5.0 --origin https://<dashboard>
```
Everything must PASS except **WhatsApp bot is on** (it comes on in step 4).
`launch_check.py` only reads; it is safe to run any time.

### 2. Make the pilot shop
In the Azure portal: **Cloud Shell** (Bash), which may reach the database:
```
git clone https://github.com/Sarab-Rehman-1918/ShopPilot.git && cd ShopPilot
pip install --user "psycopg[binary]==3.3.10" "bcrypt==5.1.0"
read -s -p "shoppilot_prod password: " P; echo
export DATABASE_URL="postgresql://shoppilot_prod:$P@shoppilot-db.postgres.database.azure.com:5432/shoppilot_prod?sslmode=require"; unset P
python3 -m server.create_shop --name "Shop Name" --owner-name "Owner" --owner-phone 0300-1234567 --plan retail
python3 -m server.create_shop --name "Shop Name" --owner-name "Owner" --owner-phone 0300-1234567 --plan retail --confirm --pin
```
The first run is a dry run. The second asks for the owner's password and the shop PIN (they are not
shown, not saved in the history). Give the password to the owner in person. Then close Cloud Shell.
The script refuses the test database `shoppilot`.

### 3. Load the electronics catalogue
From any computer (it uses the API, not the database):
```
py server/load_catalogue.py --base https://<production>/api/v1 --phone 0300-1234567 --csv catalogue.csv
py server/load_catalogue.py --base https://<production>/api/v1 --phone 0300-1234567 --csv catalogue.csv --confirm "Shop Name"
```
The first run lists the rows with problems and saves nothing. Fix them in the CSV and run it again.
The second run saves, only if the shop name is typed exactly.

### 4. Connect the live number (Sarab)
1. Web app `shoppilot-prod` → Environment variables → add the four `WA_...` settings of the **live**
   number, plus `GEMINI_API_KEY` (Parser, change reader, voice) and `GROQ_API_KEY` (voice backup), and
   `CORS_ORIGINS` (the dashboard's address, from Shahwaiz) → Apply (the app restarts). Never `BOT_TEST_MODE`.
2. Meta → WhatsApp → Configuration → Callback URL `https://<production>/bot/webhook`, the same verify
   token → **Verify and save** → subscribe to **messages**.
3. `py server/launch_check.py https://<production> --release v0.5.0 --origin https://<dashboard>`
   → now **everything** passes.

### 5. Pass one live bill
A team member is the customer, from their own phone (they agree to get bills first).
1. The shop owner forwards a small real order to the live number and types the customer's name.
2. The invoice PDF arrives on the customer's phone → **Confirm**.
3. Dashboard: the bill has a number, the item's stock went down by the quantity, the khata shows the total.
4. The customer sends a payment screenshot → the owner taps **Paid** → the khata goes back to 0.
5. The owner marks it delivered.
6. `GET /ops/usage` (team only, section "Team-only checks") shows the messages of this bill and their cost.

Write it in the test plan as passed, with the bill number and time. **ShopPilot is live.**
From now on: the daily bug sort (fulltest/BUGS.md).

### If the live bill goes wrong
- Wrong money, stock or khata, or a customer gets the wrong bill: **switch the bot off** at once
  (remove one `WA_...` setting from `shoppilot-prod` → Apply). Customers then get nothing more.
- Cancel the bad bill on the dashboard (stock and khata go back exactly).
- Open a P0 bug, fix it on the test server, release the next tag, run steps 4 and 5 again.

---

## Releasing (one command)
Everything merged into `main` is on the test server first. When it has been tested there:
```
git fetch origin && git tag v0.6.0 origin/main && git push origin v0.6.0
```
Use the next number each time (v0.6.0, v0.7.0, ...). The release job refuses a tag that is not on `main`.
If the new version cannot start (for example a database update fails), the `/health` check fails, the run turns
red and the old version keeps running. Read why in the web app's **Log stream**.

**Going back to the previous release:** Actions → open the run of the previous tag → **Re-run all jobs**.
Database updates are not undone; Ali's migrations only add things, so older code still works with them.

## Restoring a backup (also test case N3 in the test plan: do it once before launch)
Two kinds of backup exist:
- **Azure's own** (database server → *Backup and restore*): any moment of the last 7 days, restored as a
  **new** server. Use it if the whole server is lost.
- **Our nightly copies** (`.dump` files): one database at a time, kept 30 days, survive even if the database
  server or its resource group is deleted.

Restoring a nightly copy into a new database, to check it (never over the real one):
1. Storage account → `backups` → open the file → **Download**.
2. Cloud Shell → **Manage files → Upload** the file.
3. ```
   psql "host=shoppilot-db.postgres.database.azure.com dbname=postgres user=shoppilot_admin sslmode=require" -c "CREATE DATABASE restore_check"
   pg_restore --no-owner --no-privileges --dbname "host=shoppilot-db.postgres.database.azure.com dbname=restore_check user=shoppilot_admin sslmode=require" 2026-12-20_0312.dump
   psql "host=shoppilot-db.postgres.database.azure.com dbname=restore_check user=shoppilot_admin sslmode=require" -c "SELECT count(*) FROM bills"
   ```
4. The count matches production → the backup works. Then delete it:
   `psql "... dbname=postgres ..." -c "DROP DATABASE restore_check"`, and delete the uploaded file.

## Team-only checks
Both need the header `X-Jobs-Secret: <JOBS_SECRET>` (production's). Do not run them from a shared computer.
- `POST /ops/backup`: makes a backup now (what the nightly timer calls).
- `GET /ops/usage?month=2026-12`: every shop's WhatsApp messages, cost and **cost per bill** this month. These are the real numbers
  for the budget sheet and the finance plan.
