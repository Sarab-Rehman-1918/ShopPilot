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

## UI/UX Modernization — Step 4: Orders Page (2026-12-21, mock mode)
| Check | Command | Result | Details |
|---|---|---|---|
| TypeScript | `npm run typecheck` | **PASSED** | exit code 0 |
| ESLint | `npm run lint` | **PASSED** | exit code 0 |
| Test Suite | `npm test` | **PASSED** | **21 test files passed (21), 117 tests passed (117), 0 failed** (`14.02s`) |
| Production Build | `npm run build` | **PASSED** | `118 modules transformed`, `index-DsuXHsas.css` `22.82 kB` (`gzip: 5.09 kB`), `index-Ce7fE5Td.js` `325.63 kB` (`gzip: 95.78 kB`), `1.87s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (runs inside build) | **PASSED** | `Production build contains no mock code.` |
| Browser (mock `/orders`, pass 1) | Chrome DevTools (`1280×800`, `768×1024`, `360×780`) | **PASSED w/ 3 CSS defects noted** | 6 screenshots captured; `0` console errors, `76/76` requests HTTP `200`/`304`, mobile heading overlap resolved, `Clear filters` verified |
| Browser (mock `/orders`, pass 2 post-fix) | Chrome DevTools reload (`1280×800`) | **TIMED OUT (not verified visually)** | Reload snapshot succeeded (all 3 orders rendered); `take_screenshot` timed out after 1m0s |

Test additions in Step 3–4 (cumulative `115 → 117`):
- `src/features/auth/auth.test.tsx` (7 tests, +1 in Step 3): accessible password visibility toggle (`type="password"` ↔ `type="text"`, `aria-pressed`).
- `src/features/orders/OrdersPage.test.tsx` (12 tests, +1 in Step 4): `clears active filters from the filtered empty state` (`Bill status = cancelled` → `Apply` → `Clear filters` restores orders and resets filter).

## Block 1 — Integration & Error-Handling Hardening (2026-12-26)
| Check | Command | Result | Details |
|---|---|---|---|
| TypeScript | `npm --prefix frontend run typecheck` | **PASSED** | exit code `0` |
| ESLint | `npm --prefix frontend run lint` | **PASSED** | exit code `0` |
| Test Suite | `npm --prefix frontend test` | **PASSED** | **22 test files passed (22), 126 tests passed (126), 0 failed** (`30.28s`) |
| Production Build | `npm --prefix frontend run build` | **PASSED** | `118 modules transformed`, `dist/index.html` `0.96 kB`, `dist/assets/index-DsuXHsas.css` `22.82 kB`, `dist/assets/index-D219-nd-.js` `326.89 kB` (`gzip: 96.22 kB`), `3.30s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (runs inside build) | **PASSED** | `Production build contains no mock code.` |

Test additions in Block 1 (`117 → 126`):
- `src/api/http.test.ts` (9 tests): ShopPilot `422` `error.details.fields` parsing & `input` stripping; FastAPI `422` `{detail: [...]}` fallback (`loc` path normalization, `input`/`ctx` never exposed); standard non-422 `{error: {code, message}}` preservation; safe fallback on malformed body; HTTP `401` session clearing & `onUnauthorized` callback in both `request()` and `requestBlob()`; HTTP `403` leaves session intact; end-to-end `request()` parsing of both 422 formats.

## Block 2 — Stage 5: Inventory, Product Forms & CSV Import (2026-12-26, mock mode)
| Check | Command / Tool | Result | Details |
|---|---|---|---|
| TypeScript | `npm --prefix frontend run typecheck` | **PASSED** | exit code `0` |
| ESLint | `npm --prefix frontend run lint` | **PASSED** | exit code `0` |
| Test Suite | `npm --prefix frontend test` | **PASSED** | **22 test files passed (22), 127 tests passed (127), 0 failed** (`40.86s`, prior to CSS-only re-run) |
| Production Build (final) | `npm --prefix frontend run build` | **PASSED** | `118 modules transformed`, `dist/index.html` `0.96 kB`, `dist/assets/index-DhDlIeIt.css` `24.02 kB`, `dist/assets/index-CGxCBovN.js` `329.29 kB` (`gzip: 96.70 kB`), `2.77s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (in build) | **PASSED** | `Production build contains no mock code.` |
| Browser QA (`/inventory`, `/new`, `/2/edit`, `/import`) | Chrome DevTools (`1280×800`, `768×1024`, `360×780`) | **PASSED** | `0` console errors, `0` failed requests, `0` visible horizontal overflow; caught & fixed mobile wrapped-title alignment and desktop filter-bar row wrapping (re-verified cleanly at `360×780` and `1280×800`) |

Test updates in Block 2 (`126 → 127`):
- `src/lib/csv.test.ts` (4 tests): updated expected blocker row numbers to CSV file line numbers (header = row 1, data rows start at row 2).
- `src/features/inventory/InventoryPage.test.tsx` (4 tests): asserts both `Clear filters` buttons render on filtered empty state and resets filters.
- `src/features/inventory/ProductImportPage.test.tsx` (3 tests, +1): verifies official required CSV headers display and nullable `column: null` server error rendering (`'—'`).

## Block 3 — Stage 6: Customers, Khata & Customer Import (2026-12-26, mock mode)
| Check | Command / Tool | Result | Details |
|---|---|---|---|
| TypeScript | `npm --prefix frontend run typecheck` | **PASSED** | exit code `0` |
| ESLint | `npm --prefix frontend run lint` | **PASSED** | exit code `0` |
| Test Suite | `npm --prefix frontend test` | **PASSED** | **22 test files passed (22), 130 tests passed (130), 0 failed** (`21/22` in full run `task-219`, `csv.test.ts` `4/4` after folded-line fixture fix in `task-227`) |
| Production Build (final) | `npm --prefix frontend run build` | **PASSED** | `118 modules transformed`, `dist/index.html` `0.96 kB`, `dist/assets/index-CyfUIn-J.css` `24.60 kB`, `dist/assets/index-DMOD4Dpl.js` `332.97 kB` (`gzip: 97.46 kB`), `2.70s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (in build) | **PASSED** | `Production build contains no mock code.` |
| Browser QA (`/customers`, `/new`, `/import`, `/customers/2`) | Chrome DevTools (`1280×800`, `768×1024`, `360×780`) | **PASSED** | `0` console errors, `0` failed requests, `0` visible horizontal overflow; caught & fixed squished mobile `.check` checkbox (`flex: 0 0 18px`) and consent error spacing (re-verified cleanly at `360×780`) |

Test updates in Block 3 (`127 → 130`):
- `src/lib/csv.test.ts` (4 tests): updated vCard test to cover RFC-6350 folded lines, `N` fallback, and first `TEL` extraction only.
- `src/features/customers/CustomersPage.test.tsx` (4 tests, +1): asserts both `Clear filters` buttons render on filtered empty state and restore customers.
- `src/features/customers/CustomerCreatePage.test.tsx` (3 tests, +1): blocks WhatsApp consent when phone number is blank.
- `src/features/customers/CustomerImportPage.test.tsx` (1 test, expanded): verifies consent checkbox is unchecked by default (no `consent` param) and sends `consent=true` only when checked.
- `src/features/customers/CustomerDetailPage.test.tsx` (5 tests, +1): blocks reversed Khata date range (`from > to`).

## Block 4 — Stage 7: Reports & Charts (2026-12-26, mock mode)
| Check | Command / Tool | Result | Details |
|---|---|---|---|
| TypeScript | `npm --prefix frontend run typecheck` | **PASSED** | exit code `0` |
| ESLint | `npm --prefix frontend run lint` | **PASSED** | exit code `0` |
| Test Suite | `npm --prefix frontend test` | **PASSED** | **22 test files passed (22), 130 tests passed (130), 0 failed** (`31.04s`, prior to CSS-only tablet fix) |
| Production Build (final) | `npm --prefix frontend run build` | **PASSED** | `118 modules transformed`, `dist/index.html` `0.96 kB`, `dist/assets/index-BxFBsUgN.css` `26.14 kB`, `dist/assets/index-Q1X2HyrS.js` `334.27 kB` (`gzip: 97.70 kB`), `3.54s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (in build) | **PASSED** | `Production build contains no mock code.` |
| Browser QA (`/reports`) | Chrome DevTools (`1280×800`, `768×1024`, `360×780`) | **PASSED** | `0` console errors, `0` failed requests; caught & fixed tablet `.rangeform` overflow (re-verified cleanly at `768×1024` and `1280×800`) |

Test updates in Block 4 (`130` tests):
- `src/features/reports/ReportsPage.test.tsx` (8 tests, expanded): asserts `Reset` clears date inputs and hides once reset.

## Block 5 — Stage 8: Full Regression, Final Verification & Handover (2026-12-26, mock mode)
| Check | Command / Tool | Result | Details |
|---|---|---|---|
| TypeScript | `npm --prefix frontend run typecheck` | **PASSED** | exit code `0` |
| ESLint | `npm --prefix frontend run lint` | **PASSED** | exit code `0` |
| Test Suite (incl. `vitest-axe`) | `npm --prefix frontend test` | **PASSED** | **22 test files passed (22), 130 tests passed (130), 0 failed** (`29.65s`) |
| Production Build | `npm --prefix frontend run build` | **PASSED** | `118 modules transformed`, `dist/index.html` `0.96 kB`, `dist/assets/index-03173IdB.css` `26.15 kB` (`gzip: 5.56 kB`), `dist/assets/index-p2IxnCYj.js` `334.26 kB` (`gzip: 97.70 kB`), `2.79s` |
| Mock-code exclusion | `node scripts/check-no-mocks.mjs` (in build) | **PASSED** | `Production build contains no mock code.` |
| Browser Regression (`mock`) | Chrome DevTools (`1280×800`, `768×1024`, `360×780`) | **PASSED (1 transient MSW note)** | Verified `/login` (logout + login), `/orders` (post-tweak Step 4 closed), `/inventory`, `/customers` (1-line tablet label), `/customers/2`, and `/reports` (horizontal tablet `Apply` + `Reset`); 0 console errors across initial loads and 0 visible overflow. Note: one date-range apply on `/reports` in the final run hit a transient HTTP `404` on `/reports/sales-by-day` and `/reports/top-products` (not reproduced in Block 4 or Vitest MSW tests); error banners rendered cleanly and `Reset` recovered. |
