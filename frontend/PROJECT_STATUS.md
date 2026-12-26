# PROJECT_STATUS.md (v0.5.1 — Stages 1–8 / Blocks 1–5 complete; read-only live GET verified)

Legend (verification levels are kept separate, see the matrix below):
- **AUTHORED**: written in source/tests.
- **TESTED LOCALLY (mocks)**: covered by automated tests (jsdom + stubbed fetch + MSW; 21 test files, 117 tests passed). This is **not** live-API verification.
- **LIVE-VERIFIED (read-only GET)**: confirmed via read-only browser smoke test against Hannan's shared test server (`ABC Traders (DEMO)`). **No live write operations have been run.**
- **BROWSER-VERIFIED**: opened and checked in Chrome against `http://localhost:5173`.
- **NOT IMPLEMENTED / BLOCKED**: as stated.

| Item | Status |
|---|---|
| Screen plan (`docs/SCREEN_PLAN.html`) | AUTHORED |
| Login, session restore, route guard, sign-out, 401 handling, login diagnostics | TESTED LOCALLY (mocks) |
| Orders board: filters, paging, 3 separate badges, authenticated PDF blob + popup/fallback, mark delivered, empty/error/retry, Step 4 UI redesign | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock, `1280×800`, `768×1024`, `360×780`, post-tweak check closed in Block 5)** |
| Inventory list: search, category/stock filters, distinct stock badges, table at 768px+ / cards below, edit/add/import links, Stage 5 polish | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock, `1280×800`, `768×1024`, `360×780`)** |
| Week 3 Product forms: Add product (`POST /products`), Edit product (`GET/PATCH /products/{id}`), bad-price & missing-unit blocking, read-only stock notice, Stage 5 headers | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock)** |
| Week 3 Product CSV import: file validation, RFC-4180 CSV preview, bad-price/missing-unit blockers (row 1 = header), official CSV column hints, nullable server error columns, server `dry_run=true`/`false` import | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock)** |
| Week 3 Customers list: search, type & balance filters, paging, empty/error/retry, `Clear filters`, Stage 6 polish | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock, `1280×800`, `768×1024`, `360×780`)** |
| Week 3 Customer creation: `POST /customers`, explicit unchecked-by-default WhatsApp consent (DEC-016), phone-required-for-consent client check | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock)** |
| Week 3 Customer import: `.csv` and `.vcf` vCard preview (folded lines, `N` fallback, first `TEL`), expected format hints, unchecked-by-default `consent=true` checkbox (`DEC-034`), `dry_run=true`/`false` import | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock)** |
| Week 3 Customer detail, Khata ledger & WhatsApp reminder: `GET /customers/{id}`, `GET /customers/{id}/khata` with validated date filters, `GET /customers/{id}/reminder-link` (`https://wa.me/` verified, disabled with reason if no phone or zero balance) | TESTED LOCALLY (mocks) & **BROWSER-VERIFIED (mock, `1280×800`, `768×1024`, `360×780`)** |
| Accessibility: labels, skip link, focus to content on route change and to results on filter/page, live regions, `vitest-axe` automated checks on all built screens | TESTED LOCALLY (mocks) (jsdom `axe`; rendered CSS contrast & screen-reader check require real browser) |
| MSW v2 mock layer (`src/mocks/handlers.ts`, `src/mocks/browser.ts`, 60 fixtures) | TESTED LOCALLY (mocks) in Node test server; browser dev-server (`npm run dev:mock`) AUTHORED (not interactively opened in browser here) |
| Production exclusion (`import.meta.env.DEV` guard, `mock-public/` separate from `public/`, `scripts/check-no-mocks.mjs`) | TESTED LOCALLY (mocks) (`npm run build` passes `check-no-mocks.mjs`) |
| Week 4 Sales reports (`/reports`): summary cards with period selector, daily sales SVG chart (gridlines + legend) with table view, top products, unpaid by customer (links to khata), date-range filter + Reset, per-section loading/empty/error/retry, Stage 7 polish | **TESTED LOCALLY (mocks) & BROWSER-VERIFIED (mock, `1280×800`, `768×1024`, `360×780`)** |
| Live API switch against Hannan's test server | **READ-ONLY LIVE-VERIFIED (v0.5.1, 2026-12-21).** Block B live config (`dev:live`, `.env.live`, warning banner) and all read-only GET workflows verified in Chrome against `ABC Traders (DEMO)`. Live writes unverified (shared demo data). Open risks: `RISK-LIVE-3` (401/403), `RISK-LIVE-4` (422 `{detail: [...]}`). |
| Clean finish & Demo view | NOT IMPLEMENTED (Weeks 5-6) |
| Azure Static Web Apps preview and CI | ENVIRONMENT-BLOCKED (pending credentials `REQ-HOST-001` / `D-007`, `D-014`) |

Authoritative external requirements & teammate requests: [docs/TEAM_REQUIREMENTS_REGISTER.md](docs/TEAM_REQUIREMENTS_REGISTER.md).

Known limits:
- `jsdom` does not compute CSS layout/color contrast (`axe` marks `color-contrast` incomplete in `jsdom`; verify visually in Chrome/Firefox DevTools).
- Table-to-card CSS (`display: grid` on `<tr>` below 768px) should be spot-checked in a real mobile screen reader during Week 5 QA.

## Verified checks (Step 4 Orders redesign, 2026-12-21)
| Check | Result |
|---|---|
| `npm run typecheck` | Passed (exit code `0`) |
| `npm run lint` | Passed (exit code `0`) |
| `npm test` | **21 test files passed (21), 117 tests passed (117), 0 failed** (`14.02s`) |
| `npm run build` | Passed (`118 modules transformed`, `1.87s`) |
| Production build mock-code exclusion (`scripts/check-no-mocks.mjs`) | Passed (`Production build contains no mock code.`) |
| Browser verification (mock, `/orders`, pass 1) | 6 screenshots captured (`1280×800`, `768×1024`, `360×780`), `0` console errors, `76/76` requests HTTP `200`/`304`, mobile heading clearance passed |
| Browser re-verification (post-tweak CSS pass 2) | **Pending / timed out** on `1280×800` `take_screenshot` (`context deadline exceeded` after 1m0s); reload snapshot confirmed all 3 orders loaded |

*(Earlier v0.5.1 live smoke-test baseline: `115/115` tests, read-only live GET `14/14` HTTP `200` against `ABC Traders (DEMO)` — preserved in `TEST_REPORT.md`.)*

## Verification matrix
| Area | Implemented | Tested locally (mocks / MSW) | Live-verified | Browser-verified |
|---|---|---|---|---|
| Auth, session restore, route guard, Live badge, test-server warning | Yes | Yes | **Yes (login + `/auth/me` GET)**; 401/403 expiry unverified (`RISK-LIVE-3`) | Yes (`http://localhost:5173`) |
| Orders board: list, filters, paging, badges, PDF blob GET | Yes | Yes | **Yes (GET + PDF blob)**; draft/expired due-label fix verified | Yes |
| Orders board: `Mark delivered` (write) | Yes | Yes | **No** (write not approved on shared demo data) | Mock-only |
| Inventory list, search, category/stock filters, pagination, `Clear filters`, edit GET load | Yes | Yes | **Yes (GET only)**; `Clear filters` reset verified | Yes |
| Inventory: create/edit product & CSV import (writes) | Yes | Yes | **No** (write not approved on shared demo data) | Mock-only |
| Customers list, search, detail, formatted WhatsApp consent, Khata ledger | Yes | Yes | **Yes (GET only)**; `Opted in (contact card)` verified | Yes |
| Customers: create, CSV/VCF import (writes), WhatsApp reminder trigger | Yes | Yes | **No** (not triggered on shared demo data) | Mock-only |
| Sales reports (summary, chart/table, top products, unpaid, capitalized labels) | Yes | Yes | **Yes (all 4 GET endpoints)** | Yes |
| Mock/live mode switch and mock exclusion from production | Yes | Yes (build check passed) | n/a | Live banner verified |
| Bot-dependent workflows (customer confirm/pay, invoice send, order-status changes) | Not built (out of frontend scope) | Sample-based only | **Not possible**: bot and AI are not deployed | n/a |

## Live backend status (v0.5.1, 2026-12-21)
- **Reported by Hannan (2026-12-19):** Base `https://shoppilot-bdh2dxd8d0h6enft.uaenorth-01.azurewebsites.net/api/v1`; Swagger at `/api/v1/docs`; backend version `0.4.0`; 41 endpoints working; `/messages/usage` not ready; WhatsApp bot and AI not deployed; test server with demo data, not production; token valid 7 days; CORS confirmed for `http://localhost:5173` with credentials (deployed dashboard origin is a later task).
- **Checked by us (read-only live verification, 2026-12-21):**
  - OpenAPI `0.4.0` specification (`docs/contract/openapi_0.4.0.json`) is saved and compared offline (`docs/OPENAPI_DISCREPANCY_REPORT.md`, decisions `DEC-033`–`DEC-041`).
  - Browser smoke test against `ABC Traders (DEMO)` at `http://localhost:5173` succeeded with `0` JS console errors and `14/14` GET API calls returning HTTP `200` (auth/me, orders list + PDF blob GET, inventory list/search/filters/pagination/`Clear filters` + edit GET load, customers list/search/detail/consent + Khata ledger, and all 4 report GET endpoints).
  - CORS for `http://localhost:5173` works in the browser for authenticated GET requests and login.
  - **Not checked live:** write operations (`POST`/`PATCH`/imports/`deliver`), reminder link trigger, `/jobs`, `reset-demo`, HTTP 401/403 expiry (`RISK-LIVE-3`), and FastAPI 422 `{detail: [...]}` body shape (`RISK-LIVE-4`).
- Open discrepancy: **DISC-001** (login phone format), see `docs/TEAM_REQUIREMENTS_REGISTER.md`.
- Rules for live work: no live write operations without Shahwaiz's explicit approval; no invented or dummy data; unsupported bot features stay sample-based; `.env.mock` and mock mode are preserved.

## Phase 2 progress (updated 2026-12-21, v0.5.1)
| Item | Status |
|---|---|
| Step 1: documentation reconciliation | Done |
| Step 2: OpenAPI 0.4.0 comparison (offline; spec saved in `docs/contract/`) | Done and accepted. Decisions DEC-033 to DEC-041 |
| Block A: documentation | Done |
| Block B: live configuration (`dev:live`, `.env.live` ignored by Git, `.env.live.example`, test-server warning, single API-base rule) | **Done and verified (2026-12-21).** Vitest (`envConfig.test.tsx`, 14 tests), typecheck, lint, build, and `dev:live` startup all passed |
| Read-only live browser smoke test & 0.5.1 polish block | **Done and verified (2026-12-21).** Fixed 2 stale tests, applied 5 UI polish items (`BUG-008`–`BUG-012`), passed `21/21` files (`115/115` tests), `typecheck`, `lint`, `build`, and second live browser verification (`5/5` checks) |
| Block C: 422 `{detail: [...]}` shapes (`RISK-LIVE-4`) and 401/403 handling (`RISK-LIVE-3`) | **Done and verified (2026-12-26, Block 1).** Dual parser (`parseApiError`) in `src/api/http.ts` handles both `error.details.fields` and FastAPI `{detail: [...]}` without exposing `input`/`ctx`. Verified `backend/app/deps.py` returns `401` (not `403`). Covered by `src/api/http.test.ts` (9 tests); full suite `22/22` files (`126/126` tests) passing. |
| Consent option on customer import (DEC-034) | Decided; not yet scheduled |
**Verification summary (v0.5.1):** `115/115` tests, `typecheck`, `lint`, `build`, and mock exclusion passed. **Live-verified:** read-only GET workflows (`ABC Traders (DEMO)`). **Locally/mock-tested only:** write operations (create/edit/import/deliver) and reminder link trigger.
