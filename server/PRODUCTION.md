# Production server
Owner: Abdul Hannan (WBS Week 3, "Production server").
"Set up the real server and database on the domain, with nightly backups. A release goes live with one command."

The production server is where the live WhatsApp number will point from launch (WBS Week 5).
It runs the **same Docker image** as the test server, but:

| | Test server | Production server |
|---|---|---|
| Gets a new version | on every push to `main` | only when someone pushes a **release tag** (`v0.5.0`) |
| Database | `shoppilot` (demo shops only, made by Ali) | `shoppilot_prod` (real shops) with its own login |
| Database tables updated | by hand (docs/RUNBOOK.md case E) | by itself on start (`MIGRATE_ON_START=1`) |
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
   CREATE DATABASE shoppilot_prod OWNER shoppilot_prod;
   \c shoppilot_prod
   CREATE EXTENSION IF NOT EXISTS pg_trgm;
   \q
   ```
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
2. **Settings → Configuration → General settings**: **HTTPS Only: On**, **Always on: On**,
   **SCM Basic Auth Publishing: On** (needed for the publish profile, as on the test server). Save.
3. **Settings → Environment variables → App settings** (values are private):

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
4. **Overview → Download publish profile**. Send it to Sarab **privately**, then delete your copy.

### 4. GitHub (Sarab: repo → Settings → Secrets and variables → Actions)
| Name | Kind | Value |
|---|---|---|
| `AZURE_PROD_WEBAPP_NAME` | Variable | `shoppilot-prod` |
| `AZURE_PROD_PUBLISH_PROFILE` | Secret | the publish profile file's contents |
| `PROD_SERVER_URL` | Variable | the web app's address (later the domain), no `/` at the end |
| `PROD_JOBS_SECRET` | Secret | the same text as `JOBS_SECRET` in step 3 |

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
