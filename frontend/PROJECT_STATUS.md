# PROJECT_STATUS.md (v0.5.1 — read-only live-verified against test server)

Legend (verification levels are kept separate, see the matrix below):
- **AUTHORED**: written in source/tests.
- **TESTED LOCALLY (mocks)**: covered by automated tests (jsdom + stubbed fetch + MSW; 21 test files, 115 tests passed). This is **not** live-API verification.
- **LIVE-VERIFIED (read-only GET)**: confirmed via read-only browser smoke test against Hannan's shared test server (`ABC Traders (DEMO)`). **No live write operations have been run.**
- **BROWSER-VERIFIED**: opened and checked in Chrome against `http://localhost:5173`.
- **NOT IMPLEMENTED / BLOCKED**: as stated.

| Item | Status |
|---|---|
| Screen plan (`docs/SCREEN_PLAN.html`) | AUTHORED |
| Login, session restore, route guard, sign-out, 401 handling, login diagnostics | TESTED LOCALLY (mocks) |
| Orders board: filters, paging, 3 separate badges, authenticated PDF blob + popup/fallback, mark delivered, empty/error/retry | TESTED LOCALLY (mocks) |
| Inventory list: search, category/stock filters, distinct stock badges, table at 768px+ / cards below, edit/add/import links | TESTED LOCALLY (mocks) |
| Week 3 Product forms: Add product (`POST /products`), Edit product (`GET/PATCH /products/{id}`), bad-price & missing-unit blocking, read-only stock notice | TESTED LOCALLY (mocks) |
| Week 3 Product CSV import: file validation, RFC-4180 CSV preview, bad-price/missing-unit blockers, server `dry_run=true` check & row errors table, `dry_run=false` import | TESTED LOCALLY (mocks) |
| Week 3 Customers list: search, type & balance filters, paging, empty/error/retry | TESTED LOCALLY (mocks) |
| Week 3 Customer creation: `POST /customers`, explicit unchecked-by-default WhatsApp consent (DEC-016) | TESTED LOCALLY (mocks) |
| Week 3 Customer import: `.csv` and `.vcf` vCard preview, `dry_run=true` check & row errors table, `dry_run=false` import | TESTED LOCALLY (mocks) |
| Week 3 Customer detail, Khata ledger & WhatsApp reminder: `GET /customers/{id}`, `GET /customers/{id}/khata` with date filters, `GET /customers/{id}/reminder-link` (`https://wa.me/` verified, disabled with reason if no phone or zero balance) | TESTED LOCALLY (mocks) |
| Accessibility: labels, skip link, focus to content on route change and to results on filter/page, live regions, `vitest-axe` automated checks on all built screens | TESTED LOCALLY (mocks) (jsdom `axe`; rendered CSS contrast & screen-reader check require real browser) |
| MSW v2 mock layer (`src/mocks/handlers.ts`, `src/mocks/browser.ts`, 60 fixtures) | TESTED LOCALLY (mocks) in Node test server; browser dev-server (`npm run dev:mock`) AUTHORED (not interactively opened in browser here) |
| Production exclusion (`import.meta.env.DEV` guard, `mock-public/` separate from `public/`, `scripts/check-no-mocks.mjs`) | TESTED LOCALLY (mocks) (`npm run build` passes `check-no-mocks.mjs`) |
| Week 4 Sales reports (`/reports`): summary cards with period selector, daily sales SVG chart with table view, top products, unpaid by customer (links to khata), date-range filter, per-section loading/empty/error/retry; MSW handlers; 3 new test files (19 tests incl. axe) | **TESTED LOCALLY (mocks)**: 19 tests, part of the user-run 99-test suite |
| Live API switch against Hannan's test server | **READ-ONLY LIVE-VERIFIED (v0.5.1, 2026-12-21).** Block B live config (`dev:live`, `.env.live`, warning banner) and all read-only GET workflows verified in Chrome against `ABC Traders (DEMO)`. Live writes unverified (shared demo data). Open risks: `RISK-LIVE-3` (401/403), `RISK-LIVE-4` (422 `{detail: [...]}`). |
| Clean finish & Demo view | NOT IMPLEMENTED (Weeks 5-6) |
| Azure Static Web Apps preview and CI | ENVIRONMENT-BLOCKED (pending credentials `REQ-HOST-001` / `D-007`, `D-014`) |

Authoritative external requirements & teammate requests: [docs/TEAM_REQUIREMENTS_REGISTER.md](docs/TEAM_REQUIREMENTS_REGISTER.md).

Known limits:
- `jsdom` does not compute CSS layout/color contrast (`axe` marks `color-contrast` incomplete in `jsdom`; verify visually in Chrome/Firefox DevTools).
- Table-to-card CSS (`display: grid` on `<tr>` below 768px) should be spot-checked in a real mobile screen reader during Week 5 QA.

## Verified checks (v0.5.1, 2026-12-21)
| Check | Result |
|---|---|
| `npm run typecheck` | Passed (exit code `0`) |
| `npm run lint` | Passed (exit code `0`) |
| `npm test` | **21 test files passed (21), 115 tests passed (115), 0 failed** (`19.22s`) |
| `npm run build` | Passed (`117 modules transformed`, `1.54s`) |
| Production build mock-code exclusion (`scripts/check-no-mocks.mjs`) | Passed (`Production build contains no mock code.`) |
| Read-only live browser verification (`ABC Traders (DEMO)`) | Passed (`5/5` polish checks, `14/14` GET API calls HTTP `200`, `0` JS console errors) |

*(Historical Week 4 baseline: 99 tests passed, typecheck/lint/build/mock exclusion passed — preserved in `TEST_REPORT.md`.)*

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
| Block C: 422 `{detail: [...]}` shapes (`RISK-LIVE-4`) and 401/403 handling (`RISK-LIVE-3`) | **Open / not started** (known integration risks; no code changes made) |
| Consent option on customer import (DEC-034) | Decided; not yet scheduled |
**Verification summary (v0.5.1):** `115/115` tests, `typecheck`, `lint`, `build`, and mock exclusion passed. **Live-verified:** read-only GET workflows (`ABC Traders (DEMO)`). **Locally/mock-tested only:** write operations (create/edit/import/deliver) and reminder link trigger.
