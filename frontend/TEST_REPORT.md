# TEST_REPORT.md

Verification executed on 2026-12-14 after final code edits.

## Command Results (user-run by Shahwaiz from the Week 4 folder; recorded 2026-12-19)
| Check | Command | Result | Details |
|---|---|---|---|
| TypeScript | `npm run typecheck` | **PASSED** | user-reported |
| ESLint | `npm run lint` | **PASSED** | user-reported |
| Test Suite | `npm test` | **PASSED: 99 tests, 0 failed** | user-reported; file count not reported (expected 20: 17 earlier + 3 Week 4) |
| Production Build | `npm run build` | **PASSED** | user-reported |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (runs inside the build) | **PASSED** | user-reported; I also ran the script myself on the earlier uploaded `dist/` and it passed |

*(Historical snapshot — Week 4 baseline, 2026-12-19):* All of the above ran against jsdom, stubbed fetch and MSW. At that point, **no test had been run against the live backend.** See **Live Smoke-Test Polish (0.5.1, 2026-12-21)** below for current status.

Earlier run (reported by the previous agent before Week 4): 17 files, 80 tests. 80 + 19 new Week 4 tests = 99, which matches your result.

## Test Breakdown (Weeks 1-3: 17 files, 80 tests; Week 4 adds 19, see below)
- `src/api/contract.test.ts` (17 tests): Zod schema validation against unmodified Week 2 + Week 3 sample JSON files + stock status distinction.
- `src/lib/csv.test.ts` (4 tests): RFC-4180 CSV preview, product CSV bad-price & missing/invalid-unit blockers, vCard preview, `https://wa.me/` URL validation.
- `src/lib/errors.test.ts` (3 tests): Safe error formatting, HTTP 5xx prefixing, message clipping.
- `src/lib/mode.test.tsx` (4 tests): Mock vs live resolution and `ModeBadge` rendering.
- `src/mocks/fixtures.test.ts` (1 test): Verifies all 60 sample JSON fixtures are present.
- `src/mocks/handlers.test.ts` (9 tests): MSW v2 Node server tests for auth, categories, brands, products CRUD/import, bills/deliver/PDF, customers CRUD/import/khata/reminder-link, and 501 for unmocked routes.
- `src/features/auth/sessionStorageAdapter.test.ts` (4 tests): Session save, expiry, corrupt JSON cleanup, clear.
- `src/features/auth/loginErrors.test.tsx` (5 tests): HTML reply, network error, 500, malformed JSON, 401 diagnostics without leaking secrets.
- `src/features/auth/auth.test.tsx` (6 tests): Login form axe check, anonymous redirect, bad credentials, login flow, `/auth/me` restore, 401 session clear.
- `src/features/inventory/InventoryPage.test.tsx` (3 tests): Distinct stock badges + axe, empty state, error & retry.
- `src/features/inventory/ProductFormPage.test.tsx` (2 tests): Bad-price & required-field blocking, category unit/serial defaults, `POST /products`, axe, `GET/PATCH /products/2`.
- `src/features/inventory/ProductImportPage.test.tsx` (2 tests): Non-CSV rejection, CSV preview, bad-price/missing-unit blocking, `dry_run=true` & `dry_run=false`, axe.
- `src/features/orders/OrdersPage.test.tsx` (10 tests): Separate badges, documented filter params, mark delivered, 409 error, authenticated PDF blob + `opener=null`, 404 popup close, non-PDF rejection, popup-blocked `<a download>` fallback, empty state + axe, error & retry.
- `src/features/customers/CustomersPage.test.tsx` (3 tests): Balance/type/phone rendering + axe, documented filter params, error & retry.
- `src/features/customers/CustomerCreatePage.test.tsx` (2 tests): Required name validation, consent unchecked by default (DEC-016), consent omitted when unchecked, axe.
- `src/features/customers/CustomerImportPage.test.tsx` (1 test): `.vcf` vCard preview, `dry_run=true` & `dry_run=false`, axe.
- `src/features/customers/CustomerDetailPage.test.tsx` (4 tests): Customer detail & khata ledger + axe, disabled WhatsApp reminder reasons (no phone / zero balance), exact server `wa_me_link` open + text render, 409 error & popup close.

## Residual Gaps / Environment Notes
- `npm audit` was not run here (no outbound registry network access in sandbox).
- Visual CSS color contrast and real browser/mobile screen-reader checks are not covered by `jsdom` (`axe` marks `color-contrast` incomplete in `jsdom`).
- Live backend integration against FastAPI is pending Week 4 (`D-002`).



## Week 4 (authored 2026-12-18; passed in the user-run 99-test suite)
These 19 tests were run by Shahwaiz as part of the 99-test suite (mocks only).
- `src/features/reports/ReportsPage.test.tsx` (8 tests): summary values verbatim and `period=today`, period change request, accessible chart and table toggle, date range sent only to sales-by-day/top-products and reversed range blocked, top products and unpaid link to khata, per-section empty states, independent error and retry, axe.
- `src/api/reportsContract.test.ts` (5 tests): four samples pass the schemas; a missing documented field is rejected.
- `src/mocks/reportsHandlers.test.ts` (6 tests): bearer required, bodies pass schemas, period ignored (mock-only).
Total new: 19; suite total 99 (user-run, passed).
Verified by execution this session: `check-no-mocks.mjs` on the uploaded `dist/` (pass); `formatDay`/`formatRs` outputs; report fixture field coverage.

## Phase 2 Steps 1-2 and Block A (historical snapshot, 2026-12-19)
Documentation and offline analysis only at that date. No tests were run and no code changed then, so the historical 99-test baseline applied at that point. *(Updated status: Block B and the 0.5.1 polish pass are now complete and verified with `115/115` tests and read-only live GET smoke testing; Block C remains open / not started.)*

## Block B: live configuration (2026-12-19; verified in v0.5.1 on 2026-12-21)
- **Now passing in Vitest:** `src/lib/envConfig.test.tsx` (14 tests, part of the `115`-test suite): safe example content, no credential-like keys or values, optional local `.env.live` matches the example, `.env.mock` byte-exact, script wiring (`dev:live`, `dev:mock`, `dev`, build check), `.gitignore` rules, mode selection from each env file, production never mocks, no notice unless marked test, API-base rule, empty-base label, and the visible warning in `ModeBadge`.
- **Historical pre-Vitest run (2026-12-19):** 15 assertions executed in Node passed; real `git check-ignore` confirmed `.env.live`, `.env.live.local`, `.env`, and `.env.local` are ignored while `.env.mock`, `.env.live.example`, and `.env.example` are not.
- **Now verified in Vite/browser (2026-12-21):** `npm run dev:live` started cleanly on `http://localhost:5173` (strict port), displayed the Live API badge and shared test-server warning, and passed the read-only GET smoke test against `ABC Traders (DEMO)`. Live write operations were not performed.

## Live Smoke-Test Polish (0.5.1, 2026-12-21)
Read-only live smoke testing against `ABC Traders (DEMO)` passed with 0 console errors and 0 failed network requests across Orders, Inventory, Customers, Khata, PDF viewing, and Reports. Following the smoke test, two stale unit tests were fixed and five polish items were addressed and verified:

| Check | Command | Result | Details |
|---|---|---|---|
| TypeScript | `npm run typecheck` | **PASSED** | exit code 0 |
| ESLint | `npm run lint` | **PASSED** | exit code 0 |
| Test Suite | `npm test` | **PASSED** | **21 test files passed (21), 115 tests passed (115), 0 failed** (`22.87s`) |
| Production Build | `npm run build` | **PASSED** | `117 modules transformed`, `dist/assets/index-4VX6mxKm.js` `317.85 kB` (`gzip: 93.55 kB`), `1.55s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (runs inside build) | **PASSED** | `Production build contains no mock code.` |

Test updates included in the 115-test suite:
- `src/features/orders/OrdersPage.test.tsx` (11 tests, +1): confirms Draft and Expired bills hide `(due Rs X)` while keeping total and `Not applicable`, and Confirmed bills still show `(due Rs X)`.
- `src/features/customers/CustomerDetailPage.test.tsx` (4 tests): verifies `opted_in` / `contact_card` renders as `Opted in (contact card)` without raw enum text.
- `src/features/inventory/InventoryPage.test.tsx` (4 tests, +1): verifies `Clear filters` appears on the filtered empty state (not on the unfiltered empty state) and resets search, category, stock, and results.
- `src/features/reports/ReportsPage.test.tsx` (8 tests): verifies capitalized summary period labels (`Today:`, `This month:`).
- `src/features/inventory/ProductFormPage.test.tsx` (2 tests): verifies retail price input retains exact `min="0.01"` and `step="0.01"` HTML attributes (`0.009999999776482582` observed in the browser AX tree is Chromium's `float32` representation).
- `src/mocks/handlers.test.ts` (9 tests): stale unmocked-endpoint test updated to `/not-mocked` while preserving `501` / `mock_not_implemented` assertions.
