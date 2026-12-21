# CHANGELOG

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
