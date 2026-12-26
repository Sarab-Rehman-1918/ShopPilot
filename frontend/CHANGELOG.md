# CHANGELOG

## Unreleased (UI/UX Modernization — `shahwaiz/frontend-v0.5.1`)
- **Block 5 — Stage 8: Full Regression, Final Verification & Handover (`global.css`, `CustomersPage.tsx`, docs)**:
  - Fixed tablet `768×1024` `.rangeform .rangeform-actions` specificity so `Apply` and `Reset` sit horizontally side-by-side inside the card.
  - Tightened `/customers` search label to `Search name, business or phone` so it stays on 1 line at `768×1024` with aligned inputs.
  - Final full verification passed: `typecheck` (exit `0`), `lint` (exit `0`), `22/22` test files (`130/130` tests including `vitest-axe`), production `build` (`index-03173IdB.css` `26.15 kB`, `index-p2IxnCYj.js` `334.26 kB`), `check-no-mocks.mjs` passed, and full browser regression across `/login`, `/orders` (closing Step 4 check), `/inventory`, `/customers`, `/customers/2`, and `/reports` at `1280×800`, `768×1024`, and `360×780`.
- **Block 4 — Stage 7: Reports & Charts (`ReportsPage.tsx`, `SalesChart.tsx`, `global.css`, `ReportsPage.test.tsx`)**:
  - Added page subtitle, inline `Period` selector beside `Summary`, `Reset` button on the date-range filter form when a range is applied, and tabular PKR formatting across all tables and unpaid totals.
  - Added subtle horizontal SVG gridlines and a `Daily sales total (PKR)` legend toolbar beside the accessible `Table view` toggle in `SalesChart.tsx`.
  - Preserved all server-provided report figures verbatim (zero client financial recalculation) and kept independent per-section loading/empty/error/retry states.
  - Fixed tablet (`768×1024`) `.rangeform` horizontal overflow by switching to a 2-column grid + row-2 action bar at `600px–1023px` and single inline row at `1024px+`.
  - Verified: `22/22` test files (`130/130` tests), `typecheck`, `lint`, `build`, mock exclusion, and browser QA at `1280×800`, `768×1024`, and `360×780` (`0` console errors, `0` failed requests, `0` horizontal overflow).
- **Block 3 — Stage 6: Customers, Khata & Customer Import (`services.ts`, `csv.ts`, `CustomersPage.tsx`, `CustomerCreatePage.tsx`, `CustomerImportPage.tsx`, `CustomerDetailPage.tsx`, `global.css`, tests)**:
  - Aligned `parseVcfPreview()` with `backend/app/services/csv_import.py`: unfolds RFC-6350 folded lines, falls back to `N` when `FN` is missing, and extracts only the first `TEL` number.
  - Added `CUSTOMER_CSV_REQUIRED` / `CUSTOMER_CSV_OPTIONAL` column reference card on `CustomerImportPage`, explicit note that importing a phone number never implies consent, unchecked-by-default WhatsApp consent checkbox (`DEC-034`, sends `consent=true` only when checked), and nullable `column ?? '—'` error rendering.
  - Added client-side validation in `CustomerCreatePage` blocking WhatsApp consent when phone is blank (matching backend `422 phone_needed`).
  - Upgraded `CustomersPage` with subtitle, `SearchIcon` inline desktop filter bar, `Clear filters` button (filter bar + filtered empty state), result count, flash check icon, and tabular PKR balances.
  - Added reversed date-range (`from > to`) validation on `CustomerDetailPage` Khata filter and responsive filter styling; fixed global `.check` checkbox flex-shrink bug on mobile (`360×780`).
  - Verified: `22/22` test files (`130/130` tests), `typecheck`, `lint`, `build`, mock exclusion, and browser QA at `1280×800`, `768×1024`, and `360×780` (`0` console errors, `0` failed requests, `0` visible overflow).
- **Block 2 — Stage 5: Inventory, Product Forms & CSV Import (`schemas.ts`, `csv.ts`, `InventoryPage.tsx`, `ProductFormPage.tsx`, `ProductImportPage.tsx`, `global.css`, tests)**:
  - Fixed `importErrorItem.column` schema to allow `null` (matching `backend/app/services/csv_import.py` DB row errors) and rendered `'—'` safely.
  - Aligned `findProductCsvBlockers()` row numbering with backend CSV file line numbers (header = row 1, first data row = row 2).
  - Added official `PRODUCT_CSV_REQUIRED` / `PRODUCT_CSV_OPTIONAL` column reference card to `ProductImportPage`.
  - Upgraded `InventoryPage` layout to match Step 4 (`OrdersPage`): subtitle, `SearchIcon` filter grid (single inline row on desktop `1024px+`), `Clear filters` in both filter bar and filtered empty state, result count summary, flash check icon, tabular prices, and mobile card alignment fix (`360×780`).
  - Added subtitles and consistent headers on `ProductFormPage` and `ProductImportPage`; preserved read-only stock notices (`DEC-035`) and distinct stock badges (`ok`/`low`/`out`/`unknown`/`not_tracked`).
  - Verified: `22/22` test files (`127/127` tests), `typecheck`, `lint`, `build`, mock exclusion, and browser QA at `1280×800`, `768×1024`, and `360×780` (`0` console errors, `0` visible overflow).
- **Block 1 — Integration & Error-Handling Hardening (`src/api/http.ts`, `src/api/http.test.ts`)**:
  - Added `parseApiError()` supporting both ShopPilot backend `error.details.fields` and FastAPI `{detail: [...]}` 422 fallback (`DEC-033`), reused by both `request()` and `requestBlob()`.
  - Explicitly strips `input` and `ctx` so submitted values are never stored, displayed, or logged.
  - Confirmed `backend/app/deps.py` uses `HTTPBearer(auto_error=False)` and returns HTTP `401` (`not_logged_in`) rather than `403`. Added `src/api/http.test.ts` (9 tests) covering both 422 formats, secret/input non-exposure, `401` session clearing in `request()` and `requestBlob()`, and preserving session on `403` (`126/126` tests passing).
- **Step 4 — Orders (`OrdersPage.tsx`, `Icons.tsx`, `global.css`, `OrdersPage.test.tsx`)**:
  - Added page subtitle and `scroll-padding-top` / `scroll-margin-top` clearance so sticky topbar does not obscure focused headings or controls on mobile (`360×780`).
  - Reorganized filter bar into a scoped responsive grid (`.filters.orders-filters`: 1-col mobile, 2×3 tablet, 3×2 desktop) with search icon prefix, `Clear filters` button on active filters and filtered empty state, while preserving native HTML `<select>` controls and all filter behavior.
  - Improved table and stacked-card hierarchy: tabular bill numbers/dates/PKR amounts, `badge-group` alignment fixing wrapped `Needs review` spacing, `white-space: nowrap` on `Not applicable`, inline mobile/tablet `Actions` row, and `Open PDF` (secondary outlined + document icon) vs `Mark delivered` (primary solid indigo + check icon) button hierarchy.
  - Added result count summary line (`Showing X of Y orders`), success notice check icon, and `OrdersPage.test.tsx` regression test for `Clear filters` (`117/117` tests passing).
- **Step 3 — Login (`LoginPage.tsx`, `Icons.tsx`, `global.css`, `auth.test.tsx`)**: Centered card redesign, `BrandMark` lockup, accessible show/hide password toggle, icon error alert, `ModeBadge` footer (`116/116` tests passing).
- **Step 2 — App Shell & Shared Primitives (`Icons.tsx`, `AppShell.tsx`, `DataTable.tsx`, `ModeBadge.tsx`, `Pager.tsx`, `States.tsx`, `global.css`)**: Inline SVG icons, desktop sidebar, mobile bottom bar, responsive fixes.
- **Step 1 — Design Tokens & Base (`index.html`, `global.css`)**: Navy + indigo SaaS palette, typography/spacing/radius/shadow tokens, skeleton shimmer, reduced motion, inline SVG favicon.

## 0.5.1 (Live smoke-test polish, 2026-12-21)
- **Orders (`OrdersPage.tsx`)**: Hide `(due Rs X)` on non-confirmed bills (e.g. Draft, Expired) while preserving bill total, payment status, and `(due Rs X)` for confirmed bills with a balance due.
- **Customer detail (`CustomerDetailPage.tsx`)**: Format WhatsApp consent status/method into readable labels (e.g. `Opted in (contact card)`) without changing stored values or consent logic.
- **Inventory (`InventoryPage.tsx`, `States.tsx`)**: Add optional `action` slot to `EmptyState` and a `Clear filters` button on the filtered empty state to reset search, category, stock, and page.
- **Reports (`ReportsPage.tsx`)**: Display capitalized period labels (`Today`, `This week`, `This month`) in the summary range line without altering calculations or API parameters.
- **Tests**: Fixed two stale test failures in `handlers.test.ts` and `ReportsPage.test.tsx`; added/updated assertions for Orders due display, Customer consent label, Inventory clear filters, Reports period labels, and `ProductFormPage` `min="0.01"` / `step="0.01"` attributes.

## 0.5.0 (Block B, 2026-12-19)
- `dev:live` script and `.env.live` (Git-ignored) with `.env.live.example`; visible "shared test server, demo data, not production" notice in live test mode; one shared API-base rule for the HTTP client and the mode label; config tests. `.env.mock` unchanged. No error-handling or integration fixes yet.

## 0.4.2 (docs only, 2026-12-19)
- Block A: OpenAPI 0.4.0 saved to `docs/contract/` with a README; discrepancy report accepted; decisions DEC-033 to DEC-041; register verification checklist U1-U14, REQ-CONTRACT-006, closed REQ-BIZ-003; dependency rows D-024, D-025; risks RISK-LIVE-3/4. No application code or configuration changed.

## 0.4.1 (docs only, 2026-12-19)
- Documentation reconciliation for live integration Phase 2 Step 1: user-verified Week 4 results (typecheck, lint, 99 tests, build, mock exclusion), verification matrix (tested locally vs live vs browser), DISC-001, Ali/Sarab clarifications recorded as received, Hannan's backend details recorded as reported. No application code or configuration changed.

## 0.4.0 (Week 4, authored, not run)
- Sales Reports (`/reports`): summary cards and period selector, daily sales inline-SVG chart with table view, top products, unpaid by customer, date range; Zod schemas, services, MSW handlers, 19 new tests; formatDay helper. No new dependencies.

## 0.3.0 (Week 3, locally verified)
- **Week 2 handover fixes**: fixed `OrdersPage` PDF blob test (`Response` + `Content-Type: application/pdf`), added non-PDF and popup-blocked PDF tests, added `src/test/vitest-axe.d.ts` for Vitest 2 TypeScript compatibility, fixed unused `stubFetch` parameters, eliminated jsdom `canvas.getContext` stderr noise cleanly without suppressing `axe` rules, enabled React Router v7 future flags, and aligned `InventoryPage` focus-on-filter/page behavior.
- **Week 3 Product forms & CSV import**: added `ProductFormPage` (`/inventory/new`, `/inventory/:id/edit`) with category-driven defaults, spec inputs, bad-price/missing-unit validation, read-only stock notice, and `ProductImportPage` (`/inventory/import`) with RFC-4180 CSV preview, bad-price/missing-unit blockers, `dry_run=true` check, and row error table.
- **Week 3 Customers, Khata & WhatsApp reminders**: added `CustomersPage` (`/customers`), `CustomerCreatePage` (`/customers/new`) with explicit opt-in consent checkbox (DEC-016), `CustomerImportPage` (`/customers/import`) with `.csv` and `.vcf` vCard preview + `dry_run` check, and `CustomerDetailPage` (`/customers/:id`) with Khata ledger, date filtering, and server-built `wa.me` reminder workflow.
- **Contracts, MSW & Docs**: extended Zod schemas, `http.ts` (`FormData`), `services.ts`, `contract.test.ts`, and MSW handlers/tests for all Week 3 endpoints; added `docs/TEAM_REQUIREMENTS_REGISTER.md` (centralized external requirements & teammate request register + backend availability investigation), `BUG_REGISTER.md`, `TEST_REPORT.md`, and `IMPLEMENTATION_PLAN.md`, and synchronized all handover docs.

## 0.2.2
Mock layer migrated to MSW with all 60 fixtures, handler tests and a post-build exclusion check (authored, unverified).

## 0.2.1
Explicit mock/live modes (`.env.mock`, `dev:mock`, badge), reconciled `.env.example` and `README`, safe specific error messages, dev proxy option.

## 0.2.0 (Week 2, authored)
Login, session restore, guard, primitives, Inventory table, Orders board, mocks, tests, cleaned docs.

## 0.1.0 (Week 1, authored)
Scaffold, screen plan, API baseline.
