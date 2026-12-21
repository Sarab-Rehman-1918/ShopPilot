# TEAM_REQUIREMENTS_REGISTER.md

**Authoritative External Requirements, Clarifications & Team Request Register (Frontend — Shahwaiz)**  
Last updated: 2026-12-21 (v0.5.1 read-only live verification reconciliation)  
Scope authority: `docs/ShopPilot_Work_BreakDown_Structure.pdf` (Page 4)  
Contract baseline: `docs/contract/shoppilot_api.yaml` (`v0.1.0`) & `src/mocks/fixtures/*.json` (60 samples)

> This document is the centralized, authoritative record of all external dependencies, backend clarifications, sample files, credentials, configurations, and deployment/handover inputs required for the ShopPilot frontend. `DEPENDENCY_REGISTER.md` links here and preserves legacy `D-0xx` IDs for traceability.

---

## Live Backend Details (reported by Hannan, 2026-12-19; NOT verified by us)
Base `https://shoppilot-bdh2dxd8d0h6enft.uaenorth-01.azurewebsites.net/api/v1` | Swagger `/api/v1/docs` | backend 0.4.0 | 41 endpoints working | `/messages/usage` not ready | bot and AI not deployed | test server, demo data, not production | token valid 7 days | CORS: `http://localhost:5173` confirmed and tested, credentials supported.
Checked by us (2026-12-21, v0.5.1): OpenAPI `0.4.0` saved (`docs/contract/openapi_0.4.0.json`) and compared offline (`docs/OPENAPI_DISCREPANCY_REPORT.md`). Read-only browser smoke test against `ABC Traders (DEMO)` at `http://localhost:5173` passed with `0` JS console errors and `14/14` GET API calls returning HTTP `200` (including login and CORS for `localhost:5173`). Not checked: live write operations, reminder link trigger, `/jobs`, `reset-demo`, 401/403 expiry (`RISK-LIVE-3`), and 422 `{detail: [...]}` body shape (`RISK-LIVE-4`). Credentials and tokens are never recorded in this repository.

### Discrepancy Log
| ID | Discrepancy | Sources | Status |
|---|---|---|---|
| DISC-001 | Login phone format: Ali's contract and samples use `+923000000001`; Hannan wrote `0300-0000001` for the same demo account. The contract does not say whether the local form is accepted. | `auth_login_request.json`, `shoppilot_api.yaml` examples, Ali's handover (users: "+92 followed by 10 digits"), Hannan's message | **OPEN.** Frontend sends the phone as typed; no normalisation until the accepted format is established (DEC-030). Test each form exactly as supplied during the approved read-only walkthrough. |

### REQ-API-003 — Live OpenAPI Specification File (backend 0.4.0)
- **Requirement:** the `openapi.json` exposed by the Swagger UI.
- **Purpose:** Phase 2 Step 2 comparison of live paths, parameters and schemas with our schemas, endpoint list and 60 samples.
- **Owner:** Shahwaiz
- **Priority:** High
- **Status:** Verified (saved at `docs/contract/openapi_0.4.0.json` and compared offline in `docs/OPENAPI_DISCREPANCY_REPORT.md`; decisions `DEC-033`–`DEC-041`).
- **How:** open the Swagger page, click the JSON link under the title (normally `/api/v1/openapi.json`), save it as `openapi.json`, and upload it.

### REQ-BOT-001 — Bot invoice and order-status workflow limitations
- **Status:** Resolved (informational; clarified by Sarab). Bot-dependent flows (invoice send, customer confirm/pay, order-status changes) cannot be exercised live because the bot is not deployed. They stay sample-based (MSW) and are labelled as such. Exact wording not yet transcribed here; reconcile against the OpenAPI file and the original message in Phase 2 Step 2 (no new request to the team).

---

## OpenAPI 0.4.0 Reconciliation (2026-12-19)
Spec: `docs/contract/openapi_0.4.0.json`. Report: `docs/OPENAPI_DISCREPANCY_REPORT.md` (accepted). Decisions: DEC-033 to DEC-041. **None of the items below is live-verified.**

### Verification checklist (read-only unless stated)
| ID | Check | Status |
|---|---|---|
| U1 | Real 422 body shape (`GET /products?page_size=abc`, `GET /reports/sales-by-day?from=notadate`) | Open. GET probe permitted after Block B. |
| U2 | 401 vs 403 for a missing/invalid token (`GET /auth/me` without a token) | Open. GET probe permitted after Block B. Handling is Block C. |
| U3 | Login phone form accepted (DISC-001) | Open. Needs credentials you supply; no normalisation. |
| U4 | Response fields of the 15 GET operations the dashboard uses vs our schemas | Open. Permitted after you supply login credentials. |
| U5 | Meaning of `stock_status=low` | Open (GET). |
| U6 | PDF for draft/sent bills; PDF headers | Open (GET); browser-verified later (DEC-037). |
| U7 | Is `to` inclusive (bills, khata, reports) | Open (GET). |
| U8 | `GET /reports/summary` with an unknown `period` | Open (GET). |
| U9 | `PATCH /products` with null/blank fields: leave or clear | Open. Write: not approved. May already be covered by Ali's product clarification (text not in project). |
| U10 | Real import (`dry_run=false`) behavior, row numbering | Open. Write: not approved. |
| U11 | Product CSV preview header guesses vs Ali's official headers | Open. Needs Ali's supplied headers transcribed. |
| U12 | Reminder-disable rule and delivery 409 conditions vs server | Open. Needs Ali's conditions transcribed. |
| U13 | `page_size` maximum | Open (low). |
| U14 | Accepted customer phone format on create | Open. Write: not approved. |

### REQ-CONTRACT-006 — Live error and auth-failure body shapes (U1, U2)
- **Owner:** Shahwaiz (read-only probe). **Priority:** High. **Status:** Open; probe permitted after Block B. **Needed by:** Block C verification. No request to the team.

---

## Backend Availability Investigation (2026-12-14, historical; superseded by the section above)

Inspection of `.env.example`, `.env.mock`, `vite.config.ts`, `staticwebapp.config.json`, `src/api/http.ts`, `docs/contract/shoppilot_api.yaml`, `docs/ShopPilot_Proposal.pdf`, `docs/ShopPilot_Work_BreakDown_Structure.pdf`, `API_INTEGRATION.md`, and `DEPENDENCY_REGISTER.md` establishes the following:

| Investigation Item | Current Finding | Evidence |
|---|---|---|
| Deployed API Base URL | **Not available locally.** No live host, IP, or domain is configured. | `.env.example` sets `VITE_API_BASE_URL=/api/v1` and empty `VITE_DEV_PROXY_TARGET=`. |
| API Version & Base Path | **Confirmed:** `/api/v1` (`v0.1.0`). | `docs/contract/shoppilot_api.yaml` (`servers: [{ url: /api/v1 }]`), `API_INTEGRATION.md`. |
| Swagger / OpenAPI URL | **Not available locally** (only local YAML file exists). | `docs/contract/shoppilot_api.yaml` (no live `/docs` or `/openapi.json` URL recorded). |
| Test / Demo Credentials | **Sample-only credentials exist** for mock mode; live server validity unconfirmed. | `src/mocks/fixtures/auth_login_request.json` (`+923000000001` / `demo-password`). |
| Auth & Token Behavior | **Documented:** Bearer JWT (`token_type: bearer`, `expires_in: 604800` / 7 days); client-side logout; `GET /auth/me` restore. | `shoppilot_api.yaml`, `API_INTEGRATION.md`, `DECISIONS.md` (DEC-007, DEC-008). |
| CORS Configuration | **Unconfirmed / Needed Now** for Week 4 live switch (`localhost:5173` and Azure preview origin). | `DEPENDENCY_REGISTER.md` (D-002), `staticwebapp.config.json` (`connect-src 'self' https:`). |
| Health Endpoint | **Contract documented (`GET /health`)**; live status unverified. | `shoppilot_api.yaml` lines 2574–2594 (`{ status, database, version }`, `security: []`). |
| Test vs Production Distinction | **Not configured locally.** Only `Mock` vs `Live` mode distinction exists in code. | `src/lib/mode.ts`, `README.md`, `WBS` Page 3 (`Repo and test server` W1 vs `Production server` W3). |
| Deployed Endpoints / Limitations | **Unconfirmed.** `API_INTEGRATION.md` notes FastAPI backend started W2; live deployment inventory unknown. | `API_INTEGRATION.md` line 2. |
| Safe Test Data & Reset Procedure | **Pending Week 6 (`reset_demo.py`).** Demo shop (`ABC Traders (DEMO)`) defined in fixtures. | `DEPENDENCY_REGISTER.md` (D-004), `WBS` Page 5 (`Demo and release` W6). |
| HTTPS & Certificate Validity | **Unverified** (no deployed backend URL available yet). | Pending `REQ-API-001`. |

**Conclusion:** No deployed backend URL or live server evidence exists in the repository. Do **not** assume the live API is reachable until Hannan provides the deployed test URL (`REQ-API-001`) and it is verified.

---

## Sample CSV Policy

- No team-provided CSV/VCF files exist in the repository yet (`REQ-DATA-002`, `REQ-CSV-001`, `REQ-CSV-002`).
- Absence of official CSV files does **not** block frontend development: local unit tests use minimal synthetic CSV/vCard snippets strictly for UI preview and `dry_run` testing, never claiming them as official backend import templates.
- Client-side checks (`src/lib/csv.ts`) handle common header variations (`retail_price` / `Retail price incl. tax (Rs)`, `unit` / `Unit`) for preview and bad-price/missing-unit blocking, while `POST /products/import?dry_run=true` and `POST /customers/import?dry_run=true` remain authoritative.

---

## Status Legend

`Available` · `Needed Now` · `Needed Later` · `Requested` · `Received` · `Verified` · `Blocked` · `Not Required`

---

## 1. Backend Deployment and API Access

### REQ-API-001 — Deployed Test Server Base URL, OpenAPI Docs URL & Deployed Endpoint Status
- **ID:** REQ-API-001 (supersedes `D-002`)
- **Requirement:** Live FastAPI test server base URL (HTTPS), Swagger/OpenAPI docs URL (`/docs`), `/health` check confirmation, and list of which Week 2–4 endpoints are currently deployed.
- **Purpose:** Required to switch `VITE_API_BASE_URL` / `VITE_DEV_PROXY_TARGET` from MSW mocks to the real FastAPI backend (`Live data switch`, WBS Week 4) and verify live connectivity.
- **Owner:** Abdul Hannan (Backend deployment / test server) & Ali Khan (FastAPI endpoints)
- **Priority:** Critical
- **Status:** Received (reported, unverified)
- **Resolution (2026-12-19):** Hannan supplied the base URL (`https://shoppilot-bdh2dxd8d0h6enft.uaenorth-01.azurewebsites.net/api/v1`), the Swagger URL, backend 0.4.0, 41 working endpoints, `/messages/usage` not ready, test server with demo data (not production), bot and AI not deployed. Only the Swagger page was fetched once (it is served); `/health` and all API responses are unverified.
- **Needed By:** Week 4 (`Live data switch`, 21–27 Dec)
- **Exact Request:**
  > Assalam o Alaikum Hannan, I am ready to prepare the Week 4 live API integration for the ShopPilot frontend (`Live data switch`). Could you please share: (1) the deployed FastAPI test server base URL (with `/api/v1`), (2) the `/docs` URL if enabled, (3) confirmation that `GET /health` is up, and (4) which endpoints from `shoppilot_api.yaml` are currently live vs still pending? I need this before starting live integration testing; if the online server is still in progress, a local FastAPI setup command/port works temporarily.
- **Acceptance Criteria:** Reachable HTTPS URL returning `200 OK` on `GET /api/v1/health` (`{"status":"ok","database":"ok",...}`) plus an accurate list of live vs pending endpoints.
- **Date Identified:** 2026-12-05 (W1/W2 baseline); elevated to `Needed Now` 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `DEPENDENCY_REGISTER.md` (`D-002`), `.env.example`, `API_INTEGRATION.md`
- **Impact if Missing:** Week 4 `Live data switch` cannot be verified against FastAPI; app stays in MSW mock mode.
- **Workaround:** Continue building Week 4 `Sales reports` UI against MSW v2 mocks using the 4 sample `report_*.json` fixtures (`DEC-004`, `DEC-019`).
- **Notes:** Ensure test server URL is kept in untracked `.env` only, never committed with secrets.

### REQ-API-002 — Live Verification of Report & Payment-Check Endpoints for Reports Screen
- **ID:** REQ-API-002 (tracks `D-003`)
- **Requirement:** Confirmation that `GET /reports/summary`, `GET /reports/sales-by-day`, `GET /reports/top-products`, and `GET /reports/unpaid` are implemented and match the sample JSON shapes on the test server.
- **Purpose:** Required to verify Week 4 `Sales reports` against real backend SQL aggregations (`Dashboard data`, Ali Khan W4).
- **Owner:** Ali Khan (Backend)
- **Priority:** High
- **Status:** Needed Later
- **Needed By:** Week 4 (`Live data switch`, after `Sales reports` UI is built on samples)
- **Exact Request:**
  > Ali, once `GET /reports/summary`, `/reports/sales-by-day`, `/reports/top-products`, and `/reports/unpaid` are deployed on Hannan's test server, please confirm they match the Week 1 sample JSON shapes (or share any updated response fields) so I can verify the Sales Reports screen live.
- **Acceptance Criteria:** Confirmation on test server or updated sample JSONs for any changed fields.
- **Date Identified:** 2026-12-05 (`D-003`)
- **Date Received:** —
- **Evidence/Location:** `docs/contract/shoppilot_api.yaml`, `src/mocks/fixtures/report_*.json`
- **Impact if Missing:** Live Sales Reports cannot be verified (mocked UI still works).
- **Workaround:** Build Week 4 `Sales reports` against `report_summary_response.json`, `report_sales_by_day_response.json`, `report_top_products_response.json`, and `report_unpaid_response.json`.
- **Notes:** `D-003` also mentioned payments/jobs, which are out of Shahwaiz's WBS scope except for backend data feeding reports and reminder links (`DEC-003`).

---

## 2. API Contract Clarifications

### REQ-CONTRACT-001 — OpenAPI Contract & 60 Sample JSON Fixtures
- **ID:** REQ-CONTRACT-001 (tracks `D-001`)
- **Requirement:** `shoppilot_api.yaml` (`v0.1.0`) and 60 sample JSON request/response fixtures.
- **Purpose:** Contract baseline for Zod schemas, TypeScript types, and MSW v2 mock handlers.
- **Owner:** Ali Khan
- **Priority:** Critical
- **Status:** Verified
- **Needed By:** Week 1–4
- **Exact Request:** Not required (already received and verified).
- **Acceptance Criteria:** All 41 operations and 60 JSON files parse and pass `src/api/contract.test.ts` and `src/mocks/fixtures.test.ts`.
- **Date Identified:** 2026-12-05
- **Date Received:** 2026-12-05
- **Evidence/Location:** `docs/contract/shoppilot_api.yaml`, `src/mocks/fixtures/*.json`, `src/api/contract.test.ts`
- **Impact if Missing:** None (fulfilled).
- **Workaround:** None needed.
- **Notes:** Discrepancy noted: YAML schemas are `{type: object}`, so Zod schemas in `src/api/schemas.ts` are derived from the sample JSONs.

### REQ-CONTRACT-002 — 422 Validation Error `details` Shape & Spec Value Types
- **ID:** REQ-CONTRACT-002 (tracks `D-006`)
- **Requirement:** Exact JSON shape of `error.details` on HTTP `422 invalid_data` responses (for mapping server field errors to form inputs), and expected JSON types for `category.spec_keys` values (`number` vs `boolean` vs `string`).
- **Purpose:** Product create (`POST /products`), product edit (`PATCH /products/{id}`), and customer create (`POST /customers`) forms.
- **Owner:** Ali Khan
- **Priority:** Medium
- **Status:** Partly resolved: 422 structure received; `specs` value types still Needed Later
- **Resolution (2026-12-19):** Ali supplied the 422 error response structure. Spec value-type rules were not in the supplied list.
- **Needed By:** Week 4 live integration (Week 3 forms already authored with safe fallback)
- **Exact Request:**
  > Ali, two quick contract clarifications from `shoppilot_api.yaml` before live testing: (1) What exact shape does `error.details` have on `422 invalid_data` responses (e.g., `[{"field":"retail_price","message":"..."}]` or FastAPI's `detail` list) so I can highlight the matching input field? (2) Does `POST /products` enforce strict types for `specs` keys (like `capacity_ton` as float, `inverter` as boolean), or accept string values?
- **Acceptance Criteria:** Concrete JSON example of a `422` response with field errors and confirmation of `specs` typing rules.
- **Date Identified:** 2026-12-09 (`D-006`)
- **Date Received:** —
- **Evidence/Location:** `API_INTEGRATION.md` Discrepancies #3 & #7, `src/features/inventory/ProductFormPage.tsx`
- **Impact if Missing:** Server 422 errors appear as a form-level alert instead of per-field inline highlights; spec inputs might trigger 422 if backend rejects coerced types.
- **Workaround:** Form currently shows the safe `error.message` in `role="alert"` and coerces `'true'`/`'false'`/numeric strings in `ProductFormPage.tsx`.
- **Notes:** Do not guess FastAPI `details` structure; wait for Ali's sample.

### REQ-CONTRACT-003 — `GET /bills/{id}/pdf` Availability for Draft/Sent Bills & `from`/`to` Query Semantics
- **ID:** REQ-CONTRACT-003 (tracks `D-015`, `D-016`)
- **Requirement:** Confirmation on whether `GET /bills/{id}/pdf` returns a PDF or an error (`409`/`404`) for `draft` and `sent` bills, and confirmation that `GET /bills` `from`/`to` accept `YYYY-MM-DD`, whether `to` is inclusive, and default sort order.
- **Purpose:** Orders board PDF button behavior and date-range filtering accuracy.
- **Owner:** Ali Khan & Abdul Hannan
- **Priority:** Medium
- **Status:** Partly resolved: date format confirmed; PDF for draft/sent and `to` inclusivity still open
- **Resolution (2026-12-19):** The spec declares `from`/`to` as `format: date` (`YYYY-MM-DD`) on bills, khata and reports. Remaining items are U6 and U7 (GET probes).
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Ali / Hannan, for `OrdersPage` live testing: (1) Should `GET /bills/{id}/pdf` work on `draft`/`sent` bills or return 404/409 (since `pdf_url` is `null` on draft/sent samples)? (2) On `GET /bills`, are `from` and `to` `YYYY-MM-DD` dates with `to` inclusive?
- **Acceptance Criteria:** Written confirmation of PDF availability by bill status and `from`/`to` date behavior.
- **Date Identified:** 2026-12-09 (`D-015`, `D-016`)
- **Date Received:** —
- **Evidence/Location:** `API_INTEGRATION.md`, `DECISIONS.md` (DEC-010, DEC-012)
- **Impact if Missing:** Draft/sent PDF clicks may show an unexpected server refusal (handled gracefully by error alert + closing blank window).
- **Workaround:** `Open PDF` is offered on every row and cleanly closes the popup and shows the server message on 404/409 (`DEC-010`).
- **Notes:** Checked against `bills_list_response.json` and `draft_bill_response.json`.

### REQ-CONTRACT-004 — `stock_status=low` Filter Semantics
- **ID:** REQ-CONTRACT-004 (tracks `D-006`)
- **Requirement:** Clarification of whether `GET /products?stock_status=low` intentionally returns both `low` and `out` items (as in `products_list_low_response.json`) or only `low` items.
- **Purpose:** Ensure Inventory stock filter label matches backend filtering behavior.
- **Owner:** Ali Khan
- **Priority:** Low
- **Status:** Needed Later
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Ali, `products_list_low_response.json` includes both `low` and `out` stock items under `low_stock_filter`. On the live `GET /products?stock_status=low` endpoint, does `low` return only `low`, or `low` + `out`?
- **Acceptance Criteria:** Confirmation of backend filter behavior so the dropdown label ("Low" vs "Low & Out of stock") is accurate.
- **Date Identified:** 2026-12-09 (`D-006`)
- **Date Received:** —
- **Evidence/Location:** `API_INTEGRATION.md` Discrepancy #5, `src/features/inventory/InventoryPage.tsx`
- **Impact if Missing:** Minor UI label ambiguity when filtering by `Low`.
- **Workaround:** Code comment and dropdown send `low` cleanly as documented.
- **Notes:** Observed directly in `docs/contract/shoppilot_api.yaml` lines 450–499.

---

## 3. Authentication and Test Accounts

### REQ-AUTH-001 — Live Test Shop Owner Account Credentials & Multi-Shop Isolation Check Account
- **ID:** REQ-AUTH-001
- **Requirement:** Working phone number + password for the demo shop on Hannan's test server (confirming whether `+923000000001` / `demo-password` is seeded), plus optional second test shop account for verifying shop data isolation during testing.
- **Purpose:** Authenticate against the live test server during Week 4 `Live data switch` and verify 401/session restore (`GET /auth/me`) and logout cache clearing.
- **Owner:** Ali Khan / Abdul Hannan
- **Priority:** Critical
- **Status:** Received (demo login), discrepancy DISC-001 open
- **Resolution (2026-12-19):** Hannan supplied the demo login (password not recorded here). The phone was written as `0300-0000001`; the contract uses `+923000000001`. A second shop account for isolation checks was not supplied and stays Needed Later.
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Ali / Hannan, on the deployed test server, is the sample demo owner account (`+923000000001` / `demo-password` from `auth_login_request.json`) active, or do you have separate test shop credentials I should use for Week 4 live testing? (Please send via private message, not in public docs.)
- **Acceptance Criteria:** Working test-server phone + password returning HTTP `200` on `POST /api/v1/auth/login` and `GET /api/v1/auth/me`.
- **Date Identified:** 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `src/mocks/fixtures/auth_login_request.json`, `src/features/auth/LoginPage.tsx`
- **Impact if Missing:** Cannot log in to or test any protected screen against the live test server.
- **Workaround:** Mock mode (`npm run dev:mock`) uses `+923000000001` / `demo-password`.
- **Notes:** Never commit live credentials or tokens into `.env.mock`, `.env.example`, or docs (`DEC-020`).

### REQ-AUTH-002 — Auth Mechanism & Session Restore Contract
- **ID:** REQ-AUTH-002 (tracks `D-005`)
- **Requirement:** Token format, expiry, header scheme, and refresh/logout rules.
- **Purpose:** `AuthContext`, `sessionStorageAdapter`, `http.ts`.
- **Owner:** Ali Khan
- **Priority:** Critical
- **Status:** Verified
- **Needed By:** Week 2
- **Exact Request:** Not required (documented in `shoppilot_api.yaml`).
- **Acceptance Criteria:** Bearer JWT in `Authorization` header, 7-day expiry, client-side logout, `/auth/me` restore.
- **Date Identified:** 2026-12-05
- **Date Received:** 2026-12-05
- **Evidence/Location:** `src/features/auth/AuthContext.tsx`, `src/features/auth/auth.test.tsx` (6 tests passing)
- **Impact if Missing:** None (fulfilled).
- **Workaround:** None needed.
- **Notes:** `D-005` marked resolved.

---

## 4. Sample Files and Realistic Test Data

### REQ-DATA-001 — Week 1 Seeded Catalogue & Realistic Hall Road Electronics Catalogue Alignment
- **ID:** REQ-DATA-001
- **Requirement:** Seeded demo shop products/customers on the test server (or Abbas's 200-item Hall Road electronics CSV once loaded by Ali's seed script per WBS `Products` W2).
- **Purpose:** Verify realistic Urdu/Roman Urdu aliases, Hall Road model names, and category/brand mappings during live Week 4 testing.
- **Owner:** Abbas Rafique (Catalogue) & Ali Khan (Seed script)
- **Priority:** Medium
- **Status:** Needed Later
- **Needed By:** Week 4 (`Live data switch`) / Week 5 (`Team trial`)
- **Exact Request:**
  > Abbas / Ali, when the Hall Road electronics catalogue is seeded on the test server, please let me know so I can test Inventory search, aliases, and pagination against the real ~200 items.
- **Acceptance Criteria:** Test server populated with demo shop catalogue and sample customers so pagination (`page=1..N`) and search can be tested live.
- **Date Identified:** 2026-12-09 (`API_INTEGRATION.md` Discrepancy #9)
- **Date Received:** —
- **Evidence/Location:** `WBS` Page 5 (`Products` W2) & Page 6 (`Electronics catalogue` W1)
- **Impact if Missing:** Only the 9 appliance items in `products_list_response.json` are testable; real pagination (`total > 20`) isn't exercised live.
- **Workaround:** Mock fixtures cover 9 products and 3 customers; unit tests cover `Pager` component.
- **Notes:** `API_INTEGRATION.md` Discrepancy #9 already records the appliance vs Hall Road fixture difference.

### REQ-DATA-002 — Sample `.vcf` (vCard) Contact Export File from Team Phones
- **ID:** REQ-DATA-002
- **Requirement:** Real sample `.vcf` file (Android/WhatsApp multi-contact vCard export) matching what Sarab/shopkeepers export.
- **Purpose:** Verify `CustomerImportPage` vCard preview (`parseVcfPreview`) handles real phone/WhatsApp vCard exports (`VERSION:2.1`/`3.0`, `QUOTED-PRINTABLE`, multiple `TEL` lines) before `POST /customers/import`.
- **Owner:** Sarab ur Rehman / Ali Khan
- **Priority:** Low
- **Status:** Resolved (behavior); sample `.vcf` file optional
- **Resolution (2026-12-19):** Sarab clarified VCF import behavior and its iPhone-format limitation. No sample file was supplied; it is only useful for testing.
- **Needed By:** Week 4 (`Live data switch`) / Week 5 (`Team trial`)
- **Exact Request:**
  > Sarab / Ali, could you share 1 anonymized `.vcf` contact card export (2–3 fake test contacts exported from WhatsApp/Android) so I can verify our vCard preview and `POST /customers/import` handle the exact vCard format?
- **Acceptance Criteria:** Sample `.vcf` file with 2+ test contacts (no real customer PII).
- **Date Identified:** 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `src/features/customers/CustomerImportPage.tsx`, `src/lib/csv.ts`
- **Impact if Missing:** vCard preview may miss edge-case vCard 2.1 formatting, though the raw `.vcf` file is still uploaded untouched to the server.
- **Workaround:** `CustomerImportPage` sends the original `File` directly to `POST /customers/import` and uses a safe basic `BEGIN:VCARD` preview parser tested in `src/lib/csv.test.ts`.
- **Notes:** No real phone numbers should be committed to the repo.

---

## 5. CSV / VCF Import Requirements

### REQ-CSV-001 — Official Product CSV Column Headers & Row-Numbering Base
- **ID:** REQ-CSV-001 (tracks `D-012`)
- **Requirement:** Exact CSV header names expected by `POST /products/import`, whether `stock_qty` is accepted or ignored on CSV import, and whether `errors[].row` is 1-based data row or CSV file line number (including header). Also a small 3–5 row official sample CSV template.
- **Purpose:** Align `ProductImportPage` local bad-price/missing-unit pre-checks (`findProductCsvBlockers`) and preview guidance with the backend importer.
- **Owner:** Ali Khan (CSV importer) & Abbas Rafique (Catalogue CSV)
- **Priority:** High
- **Status:** Resolved (supplied by Ali)
- **Resolution (2026-12-19):** Ali supplied the official product CSV import headers and behavior (including stock handling). Exact wording not yet transcribed here; reconcile against the OpenAPI file and the original message in Phase 2 Step 2 (no new request to the team).
- **Needed By:** Week 4 live integration (Week 3 UI is authored; server dry-run works regardless, but local price/unit column detection needs confirmed header names)
- **Exact Request:**
  > Ali / Abbas, to make sure my Product CSV import screen matches the FastAPI importer: (1) What are the exact CSV column header names `POST /products/import` expects (e.g., `Retail price incl. tax (Rs)` vs `retail_price`, `Unit` vs `unit`)? (2) Is `stock_qty` allowed in the CSV or ignored? (3) Does `errors[].row` count header as row 1 or first data row as row 1? A 3-row sample CSV template with fake data would be ideal.
- **Acceptance Criteria:** Confirmed column list (or 3-row sample CSV) + confirmation of row-numbering base and `stock_qty` handling.
- **Date Identified:** 2026-12-09 (`D-012`)
- **Date Received:** —
- **Evidence/Location:** `API_INTEGRATION.md` Discrepancy #2, `src/mocks/fixtures/products_import_response.json`, `src/lib/csv.ts`
- **Impact if Missing:** Local bad-price/missing-unit pre-check might not match custom header names (server `dry_run=true` still validates and catches errors).
- **Workaround:** `findProductCsvBlockers()` currently checks normalized header names (`retail price`, `retail price incl tax rs`, `price`, `retail_price`, `unit`) and lets server `dry_run=true` remain authoritative (`DEC-018`).
- **Notes:** Follows the Sample CSV Policy (no guessed official template committed).

### REQ-CSV-002 — Official Customer CSV Column Headers
- **ID:** REQ-CSV-002
- **Requirement:** Exact CSV header names expected by `POST /customers/import` (e.g., `name`, `customer_type`, `business_name`, `phone`, `area`, consent column if any) and a 2–3 row sample CSV template.
- **Purpose:** Verify `CustomerImportPage` CSV uploads against the live backend importer.
- **Owner:** Ali Khan
- **Priority:** Medium
- **Status:** Resolved (supplied by Ali)
- **Resolution (2026-12-19):** Ali supplied the customer CSV import headers and behavior. Sarab clarified VCF behavior. Exact wording not yet transcribed here; reconcile against the OpenAPI file and the original message in Phase 2 Step 2 (no new request to the team).
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Ali, when you confirm the product CSV headers, could you also list the exact CSV column headers accepted by `POST /customers/import` (including whether a consent column is required in CSV)?
- **Acceptance Criteria:** Confirmed list of customer CSV columns (optional vs required).
- **Date Identified:** 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `src/mocks/fixtures/customers_import_response.json`, `src/features/customers/CustomerImportPage.tsx`
- **Impact if Missing:** Shopkeepers won't know exact column headers to format a new customer CSV without running `Check file` first.
- **Workaround:** `CustomerImportPage` uploads any valid `.csv`/`.vcf` file and displays server `dry_run=true` row errors verbatim.
- **Notes:** `customers_import_response.json` shows `column: "phone"`, confirming lowercase `phone` is used in at least one customer import error.

---

## 6. Business Rules and Validation

### REQ-BIZ-001 — Whether WhatsApp Consent Is Mandatory on `POST /customers`
- **ID:** REQ-BIZ-001 (tracks `D-013`)
- **Requirement:** Confirmation from Ali whether `POST /customers` accepts omitting `consent` (or `consent: null`) when creating a customer in the dashboard, or requires `consent.status = "opted_in"`.
- **Purpose:** Confirm `CustomerCreatePage` behavior (`DEC-016`: checkbox starts unchecked and omits `consent` unless checked).
- **Owner:** Ali Khan
- **Priority:** High
- **Status:** Resolved (Ali and Sarab); import consent decided
- **Resolution (2026-12-19):** DEC-034: on `POST /customers/import` the `consent` query parameter is sent only when the shopkeeper confirms the contacts agreed. Unchecked by default; applies to CSV and VCF. Implementation not yet scheduled.
- **Resolution (2026-12-19):** Ali supplied the customer consent behavior and Sarab the consent requirements. DEC-016 (explicit, unchecked-by-default consent) stays in force until confirmed against them in Phase 2 Step 2. Exact wording not yet transcribed here; reconcile against the OpenAPI file and the original message in Phase 2 Step 2 (no new request to the team).
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Ali, quick question on `POST /customers`: if the shopkeeper adds a customer on the dashboard who has NOT confirmed WhatsApp billing consent yet, does the backend allow omitting `consent` (returning 201), or is `consent` mandatory (`422`)?
- **Acceptance Criteria:** Yes/no confirmation + expected status code (`201` vs `422`) when `consent` is omitted.
- **Date Identified:** 2026-12-09 (`D-013`)
- **Date Received:** —
- **Evidence/Location:** `DECISIONS.md` (`DEC-016`), `src/features/customers/CustomerCreatePage.tsx`
- **Impact if Missing:** If backend requires `consent`, unchecked form submissions will receive `422` (which the UI will display cleanly, though helper wording may need updating).
- **Workaround:** Checkbox remains unchecked by default per `DEC-016`; `422` errors render safely via `describeError`.
- **Notes:** Never default consent to `opted_in` (`DEC-016`).

### REQ-BIZ-002 — `POST /bills/{id}/deliver` 409 Conflict Conditions & `GET /customers/{id}/reminder-link` 409 Conditions
- **ID:** REQ-BIZ-002 (tracks `D-017`)
- **Requirement:** Confirmation of all conditions under which `POST /bills/{id}/deliver` returns `409` (e.g., already delivered, not confirmed, cancelled) and under which `GET /customers/{id}/reminder-link` returns `409` (no phone, zero balance, opted out).
- **Purpose:** Ensure button enable/disable rules and error messages match backend state machine.
- **Owner:** Ali Khan
- **Priority:** Medium
- **Status:** Resolved (Ali; Sarab for the reminder workflow)
- **Resolution (2026-12-19):** Ali supplied the error conditions for bill delivery and the reminder link; Sarab clarified the one-tap reminder workflow. Exact wording not yet transcribed here; reconcile against the OpenAPI file and the original message in Phase 2 Step 2 (no new request to the team).
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Ali, what exact conditions return `409` on `POST /bills/{id}/deliver` and `GET /customers/{id}/reminder-link`? Right now I show "Mark delivered" only on confirmed undelivered bills, and disable the WhatsApp reminder if phone is missing or balance is 0; if opted-out customers also return 409, let me know.
- **Acceptance Criteria:** Confirmation of preconditions for `deliver` and `reminder-link` `409` responses.
- **Date Identified:** 2026-12-09 (`D-017`, `API_INTEGRATION.md`)
- **Date Received:** —
- **Evidence/Location:** `src/features/orders/OrdersPage.tsx`, `src/features/customers/CustomerDetailPage.tsx`
- **Impact if Missing:** Minimal — UI already shows server `409` messages via `role="alert"`.
- **Workaround:** Server decides `409`; UI renders `error.message` safely.
- **Notes:** `customer_reminder_link_response` `409` had no JSON sample in Week 1 handover.

### REQ-BIZ-003 — Product Opening Stock Action Scope Decision (Owner Approval)
- **ID:** REQ-BIZ-003
- **Requirement:** User decision on whether to keep stock excluded from Week 3 Product forms (`DEC-017`: `"Not counted yet"`) or approve adding a single `"Set opening count"` action (`POST /products/{id}/stock-movements`).
- **Purpose:** Resolve open question in `DECISIONS.md` without violating WBS scope boundaries.
- **Owner:** Shahwaiz (Project owner / user)
- **Priority:** Low
- **Status:** Closed (owner decision)
- **Resolution (2026-12-19):** DEC-035: stock editing is not added to the product edit form, so no opening-stock action is built. The backend accepts `stock_qty` on `PATCH /products/{id}`; that capability is noted, not exposed.
- **Resolution (2026-12-19):** Ali supplied the product stock and import behavior. The opening-stock action still needs explicit owner approval and is not built.
- **Needed By:** Week 5 (`Clean finish`) if ever requested
- **Exact Request:** Not required unless you choose to expand scope (`DECISIONS.md` already flags it for your approval).
- **Acceptance Criteria:** Explicit user approval to add or explicit confirmation to keep excluded.
- **Date Identified:** 2026-12-09 (`DECISIONS.md`)
- **Date Received:** —
- **Evidence/Location:** `DECISIONS.md` line 32, `API_INTEGRATION.md` line 27
- **Impact if Missing:** None; newly created products remain `"Not counted yet"` as designed.
- **Workaround:** Clear UI notice on `ProductFormPage`: `"Stock: Not counted yet. Stock cannot be set when adding a product."`
- **Notes:** Do not build out-of-WBS stock movement screens without approval.

---

## 7. CORS and Environment Configuration

### REQ-ENV-001 — Backend CORS Allowlist for Local Vite Dev & Azure Preview Origin
- **ID:** REQ-ENV-001 (tracks `D-002`)
- **Requirement:** FastAPI `CORSMiddleware` configured to allow `http://localhost:5173` (local dev) and the Azure Static Web Apps preview origin (`https://<app>.azurestaticapps.net`), allowing `Authorization` and `Content-Type` headers and `GET, POST, PATCH, OPTIONS` methods.
- **Purpose:** Allow browser requests from the React SPA when `VITE_API_BASE_URL` points directly to Hannan's test server (especially in deployed Azure preview where Vite's local proxy is not active).
- **Owner:** Abdul Hannan
- **Priority:** Critical
- **Status:** Resolved for local development (`http://localhost:5173` confirmed by Hannan and exercised during the 2026-12-21 read-only live browser smoke test); deployed origin Needed Later
- **Resolution (2026-12-19):** Hannan confirmed and tested `http://localhost:5173` is allowed and credentials are supported. The Azure Static Web Apps origin will be handled at deployment. Other origins are out of scope for now.
- **Needed By:** Week 4 (`Live data switch`)
- **Exact Request:**
  > Hannan, when configuring CORS on the FastAPI test server, please allow `http://localhost:5173` (for local live testing) and our Azure Static Web Apps URL (once created), with `Authorization` and `Content-Type` headers and `GET`, `POST`, `PATCH`, `OPTIONS` methods enabled.
- **Acceptance Criteria:** Browser preflight (`OPTIONS`) and authenticated `GET/POST/PATCH` calls succeed from `localhost:5173` / preview origin without CORS errors.
- **Date Identified:** 2026-12-05 (`D-002`)
- **Date Received:** —
- **Evidence/Location:** `.env.example`, `vite.config.ts`, `src/lib/errors.ts`
- **Impact if Missing:** Deployed frontend preview cannot call the test backend directly from browser.
- **Workaround:** Locally during development, `VITE_DEV_PROXY_TARGET` in `.env` bypasses CORS via Vite's dev proxy (`vite.config.ts`). Does not work in static production builds (`dist/`).
- **Notes:** Pair with `REQ-API-001`.

### REQ-ENV-002 — Optional Week 4 `recharts` Package Availability (Networked Install)
- **ID:** REQ-ENV-002 (tracks `D-019`)
- **Requirement:** Decision/environment check on installing `recharts` (`DEC-005`) for Week 4 `Sales reports` vs using zero-dependency accessible inline SVG bar charts + data table toggle.
- **Purpose:** Render daily sales bar chart (`GET /reports/sales-by-day`) in Week 4.
- **Owner:** Shahwaiz (User local environment)
- **Priority:** Medium
- **Status:** Resolved 2026-12-18: inline SVG chart and table view built (DEC-025); recharts not used
- **Needed By:** Week 4 (`Sales reports`)
- **Exact Request:** Ask user only if `recharts` installation is preferred over a zero-dependency accessible SVG bar chart + table switch.
- **Acceptance Criteria:** Either `recharts` installed in `package.json` on a networked machine or inline SVG chart verified in tests + `axe`.
- **Date Identified:** 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `DECISIONS.md` (`DEC-005`), `docs/SCREEN_PLAN.html` line 75
- **Impact if Missing:** None if inline SVG chart + `"Show as table"` toggle is used.
- **Workaround:** Build accessible responsive SVG bar chart + `"Show as table"` toggle with zero external npm dependencies (or install `recharts` on user's networked Fedora machine).
- **Notes:** Sandbox has no outbound npm registry access.

---

## 8. Integration and End-to-End Testing

### REQ-TEST-001 — Test Plan Sheet & Bug Board Access (P0/P1/P2 Triage)
- **ID:** REQ-TEST-001 (tracks `D-010`)
- **Requirement:** Access to Hannan's `Test plan` Google Sheet (100 test orders / WBS `Full test` W4) and GitHub bug board (`Bugs and retests` W5).
- **Purpose:** Execute Week 4 `Full test` integration checks and Week 5 `Clean finish` bug fixes (`P0`/`P1`/`P2`).
- **Owner:** Abdul Hannan
- **Priority:** Medium
- **Status:** Needed Later
- **Needed By:** Week 4 (`Full test`) / Week 5 (`Clean finish`)
- **Exact Request:**
  > Hannan, please share read/comment access to the test plan sheet and the GitHub bug board when Week 4 full testing starts so I can log and verify frontend defects (`Clean finish`).
- **Acceptance Criteria:** Shared link/access to GitHub Issues/Projects bug board and test plan sheet.
- **Date Identified:** 2026-12-05 (`D-010`)
- **Date Received:** —
- **Evidence/Location:** `WBS` Page 3 (`Test plan` W2, `Full test` W4, `Bugs and retests` W5), `DEPENDENCY_REGISTER.md` (`D-010`)
- **Impact if Missing:** No centralized cross-team bug tracking during Week 5 team trial.
- **Workaround:** Track all frontend issues locally in `BUG_REGISTER.md`.
- **Notes:** None.

### REQ-TEST-002 — Cross-Team End-to-End Order Lifecycle Test Fixtures on Test Server
- **ID:** REQ-TEST-002
- **Requirement:** Sample bills across all statuses (`draft`, `sent`, `confirmed` + `unpaid` + `not delivered`, `cancelled`, `expired`) and customers with/without phones and balances seeded on Hannan's test server before `Full test`.
- **Purpose:** Verify Orders board badges, PDF download, `Mark delivered`, Khata ledger entries, and WhatsApp reminder links end-to-end against real FastAPI state.
- **Owner:** Ali Khan & Sarab ur Rehman
- **Priority:** Medium
- **Status:** Needed Later
- **Needed By:** Week 4 (`Full test`, 21–27 Dec)
- **Exact Request:**
  > Ali / Sarab, before our Week 4 full test, please ensure the test server's demo shop has at least one draft bill, one confirmed undelivered unpaid bill, one paid delivered bill, and a customer with an unpaid balance + phone so we can verify every dashboard flow end-to-end.
- **Acceptance Criteria:** Seeded test shop state covering all dashboard states without manual DB edits.
- **Date Identified:** 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `WBS` Page 3 (`Full test` W4), `src/mocks/fixtures/bills_list_response.json`
- **Impact if Missing:** Edge states (`draft`, `needs_review`, `Mark delivered` action, reminder links) won't be exercisable during live testing.
- **Workaround:** Exercised thoroughly in MSW mock mode (`npm run dev:mock`).
- **Notes:** Matches `bills_list_response.json` + undelivered bill 2 scenario.

---

## 9. Deployment and Hosting

### REQ-HOST-001 — Azure Static Web Apps Deployment Token, CI Workflow & Production Ownership
- **ID:** REQ-HOST-001 (tracks `D-007`, `D-009`, `D-014`)
- **Requirement:** Azure Static Web Apps deployment token (kept only in GitHub Actions Secrets, never in repo), decision on who owns production deployment (`Hannan` vs `Sarab` vs `Shahwaiz`), and production `VITE_API_BASE_URL` domain.
- **Purpose:** Publish live frontend preview and production build (`staticwebapp.config.json` already authored).
- **Owner:** Abdul Hannan / Sarab ur Rehman / Shahwaiz
- **Priority:** Medium
- **Status:** Blocked (for automated CI deploy; pending external credentials)
- **Needed By:** Week 4/5 (`Production launch`, 28 Dec–3 Jan)
- **Exact Request:**
  > Hannan / Sarab, are we deploying the React dashboard to Azure Static Web Apps (using `staticwebapp.config.json`), and who will hold the deployment token / custom domain settings for Week 5 launch? Please add the token to GitHub Actions secrets rather than sending it in plain text.
- **Acceptance Criteria:** Confirmed hosting owner, production API URL (or same-origin `/api/v1` reverse proxy), and working GitHub Actions deploy secret.
- **Date Identified:** 2026-12-05 (`D-007`, `D-009`, `D-014`)
- **Date Received:** —
- **Evidence/Location:** `staticwebapp.config.json`, `DECISIONS.md` (`DEC-020`), `DEPENDENCY_REGISTER.md`
- **Impact if Missing:** Frontend cannot be hosted on Azure Static Web Apps CI; must be run or manually uploaded from `dist/`.
- **Workaround:** Production bundle builds cleanly locally (`npm run build` -> `dist/` verified mock-free via `scripts/check-no-mocks.mjs`).
- **Notes:** Never commit tokens or secrets to `.env` or repo files.

---

## 10. Security and Access Requirements

### REQ-SEC-001 — Production CSP `connect-src` Alignment with Deployed API Domain
- **ID:** REQ-SEC-001
- **Requirement:** Confirm final production API origin (same-origin `/api/v1` vs separate API subdomain) so `staticwebapp.config.json` `Content-Security-Policy` `connect-src` can be tightened from `https:` to `'self'` or the exact API origin.
- **Purpose:** Enforce least-privilege CSP in production (`DEC-007`: XSS mitigation for `sessionStorage` bearer token).
- **Owner:** Abdul Hannan & Shahwaiz
- **Priority:** Medium
- **Status:** Needed Later
- **Needed By:** Week 5 (`Production launch`)
- **Exact Request:**
  > Hannan, once the production domain is finalized, will the FastAPI API sit on the same domain (`/api/v1`) or a separate subdomain (e.g., `api.<domain>`)? I want to lock down `connect-src` in `staticwebapp.config.json` to the exact API origin.
- **Acceptance Criteria:** Final API origin confirmed and `staticwebapp.config.json` updated to exact origin (or `'self'`).
- **Date Identified:** 2026-12-14
- **Date Received:** —
- **Evidence/Location:** `staticwebapp.config.json` line 6, `DECISIONS.md` (`DEC-007`)
- **Impact if Missing:** Broader `connect-src 'self' https:` stays in place (works, but less strict than exact origin).
- **Workaround:** Current CSP `default-src 'self'; script-src 'self'; connect-src 'self' https:; frame-ancestors 'none'` blocks inline scripts and framing.
- **Notes:** No secrets involved.

---

## 11. Final Demonstration and Handover

### REQ-DEMO-001 — `reset_demo.py` / Demo Reset Runbook & Fixed Demo Click-Path Alignment
- **ID:** REQ-DEMO-001 (tracks `D-004`)
- **Requirement:** Confirmed demo reset command/API state (`reset_demo.py` by Ali W6), fixed demo shop credentials, and coordinated click-path for Week 6 `Demo view` and `Demo dry run` (`Hannan` W6).
- **Purpose:** Guarantee repeatable clean demo state across `Orders`, `Inventory`, `Customers/Khata`, `WhatsApp reminder`, and `Sales reports`.
- **Owner:** Ali Khan (`Demo and release` W6) & Abdul Hannan (`Demo dry run` W6)
- **Priority:** Low (now) / Critical (Week 6)
- **Status:** Needed Later
- **Needed By:** Week 6 (`Demo view`, 4–10 Jan)
- **Exact Request:**
  > Ali / Hannan, for Week 6 `Demo view` and `Demo dry run`, please confirm once `reset_demo.py` is tagged and share the exact seeded demo records (bills, customers, unpaid balances) so I can align the dashboard demo click-path and README runbook.
- **Acceptance Criteria:** Working demo reset procedure + verified end-to-end click path across all dashboard screens.
- **Date Identified:** 2026-12-05 (`D-004`)
- **Date Received:** —
- **Evidence/Location:** `WBS` Pages 3, 4, 5 (`Demo and release`, `Demo view`, `Demo dry run`), `DEPENDENCY_REGISTER.md` (`D-004`)
- **Impact if Missing:** Demo shop state could drift between dry runs.
- **Workaround:** In local mock mode (`npm run dev:mock`), refreshing the browser resets all MSW state (`createHandlers()` creates fresh state).
- **Notes:** Keep `README.md` setup instructions aligned at Week 6.


### REQ-CONTRACT-005 — Report Semantics (week/month, default range, what `sales_total` counts)
- **Requirement:** (1) For `GET /reports/summary`, is `week` the calendar week or the last 7 days, and `month` the calendar month or the last 30 days? (2) When `from`/`to` are omitted on `sales-by-day` and `top-products`, what range is used? Are `from`/`to` `YYYY-MM-DD` and is `to` inclusive? (3) Does `sales_total` count only confirmed (non-cancelled) bills, and does `money_received` count only confirmed payments?
- **Purpose:** Correct explanatory wording on the Reports screen. The UI shows server values and the server's `period`/`from`/`to` unchanged, so nothing is wrong without the answers.
- **Owner:** Ali Khan
- **Priority:** Low-Medium
- **Status:** Partly resolved: periods and date filtering received; what `sales_total` counts still Needed Later (Low)
- **Resolution (2026-12-19):** Ali supplied the report period definitions and date filtering.
- **Needed By:** Week 4 live data switch
- **Exact Request:**
  > Ali, three small questions about the Reports endpoints: (1) For `/reports/summary`, are `week` and `month` the calendar week/month or the last 7/30 days? (2) If `from`/`to` are left out on `/reports/sales-by-day` and `/reports/top-products`, which dates are used, and are they `YYYY-MM-DD` with `to` included? (3) Does `sales_total` include only confirmed (not cancelled) bills?
- **Workaround:** Show server values and server-supplied dates verbatim.

---

## Consolidated Live-Backend Request (copy-paste to Hannan, cc Ali)
> Assalam o Alaikum Hannan, for the Week 4 live data switch of the dashboard I need four things from the test server: (1) the deployed base URL including /api/v1, plus the /docs URL if it is enabled; (2) a yes/no that GET /api/v1/health returns status ok, and which endpoints from shoppilot_api.yaml are live; (3) a working test login (phone + password) for the demo shop, sent privately, not in the group; (4) CORS allowed for http://localhost:5173 and our Azure Static Web Apps URL, with Authorization and Content-Type headers and GET, POST, PATCH, OPTIONS. Until then I keep building on the mock data.
