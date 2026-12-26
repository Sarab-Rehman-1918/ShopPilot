# IMPLEMENTATION_PLAN.md

Scope authority: `docs/ShopPilot_Work_BreakDown_Structure.pdf` (Shahwaiz — Front end, Page 4).
Contract source: `docs/contract/shoppilot_api.yaml` v0.1.0 and 60 sample JSON files in `src/mocks/fixtures/`.

## Completed Milestones
### Week 1 — Screen plan & Dashboard base (AUTHORED / VERIFIED)
- `docs/SCREEN_PLAN.html` (360px mobile-first wireframes)
- Vite + React + TypeScript + React Router + TanStack Query + Zod + responsive CSS tokens + `AppShell`

### Week 2 — Login page, Inventory list, Orders board (LOCALLY VERIFIED)
- Auth: `LoginPage`, `AuthContext`, `RequireAuth`, `sessionStorageAdapter`, 401 session-expiry handling, safe login diagnostics
- Orders: `OrdersPage` with filters, paging, 3 separate badges (`status`, `payment_status`, `is_delivered`), authenticated PDF blob retrieval + popup/download fallback, `Mark delivered` action
- Inventory: `InventoryPage` with search/category/stock filters, distinct stock badges (`ok`, `low`, `out`, `unknown`, `not_tracked`), responsive table/card layout
- Verification fixes applied: PDF test `Response` header fix, `vitest-axe` TypeScript module augmentation, unused test parameter cleanup, jsdom canvas stub, React Router v7 future flags

### Week 3 — Product forms & CSV import; Customers & Khata (LOCALLY VERIFIED)
- Products:
  - `ProductFormPage` (`/inventory/new`, `/inventory/:id/edit`): category defaults, brand select, unit & price validation, optional category specs, aliases, read-only stock notice
  - `ProductImportPage` (`/inventory/import`): `.csv` validation, RFC-4180 CSV preview, local bad-price & missing/invalid-unit blockers, server `dry_run=true` check & row errors table, `dry_run=false` import
- Customers & Khata:
  - `CustomersPage` (`/customers`): search, type, balance filters, paging, responsive table/cards
  - `CustomerCreatePage` (`/customers/new`): required name, customer type, optional business/phone/area, explicit unchecked-by-default WhatsApp consent checkbox (DEC-016)
  - `CustomerImportPage` (`/customers/import`): `.csv` and `.vcf` vCard preview, `dry_run=true` check & row errors table, `dry_run=false` import
  - `CustomerDetailPage` (`/customers/:id`): customer profile, balance badge, Khata ledger with `from`/`to` date filters, one-tap WhatsApp reminder button opening server-built `https://wa.me/` link (disabled with explicit reason if no phone or zero balance)

## Completed & Remaining Milestones
### Week 4 — Sales reports & Live data switch (read-only)
**Status 2026-12-21 (`v0.5.1`):** Sales reports done and **read-only live-verified** against `ABC Traders (DEMO)`. Live integration Steps 1–2, Block A, Block B (`dev:live` / `.env.live` / warning banner), read-only live smoke test, and the 5-item UI polish block are done and verified (`21` files, `115/115` tests, `typecheck`, `lint`, `build`, mock exclusion). Write operations remain locally/mock-tested only. **Open risks:** Block C (`RISK-LIVE-3`: 401 vs 403 session expiry, `RISK-LIVE-4`: FastAPI `{detail: [...]}` 422 compatibility) is not started.
- `Sales reports` (`/reports`): `GET /reports/summary` (`today`/`week`/`month` selector, capitalized display labels), `GET /reports/sales-by-day` (bar chart + accessible data table toggle), `GET /reports/top-products`, `GET /reports/unpaid` (with link to customer khata).
- `Live data switch`: configured via `.env.live` / `npm run dev:live` (`VITE_API_BASE_URL`, `VITE_ENABLE_MOCKS=false`, `VITE_API_ENVIRONMENT=test`). Read-only GET flows verified live; write flows remain mock-tested only.

### Weeks 5-6 — Clean finish & Demo view
- **UI/UX Modernization (`shahwaiz/frontend-v0.5.1`, in progress):**
  - Step 1 (Design tokens, `global.css`, favicon): **DONE & APPROVED.**
  - Step 2 (Shared UI primitives, inline SVG icons, App Shell, responsive fixes): **DONE & APPROVED.**
  - Step 3 (`LoginPage` redesign + accessible password toggle): **DONE & VERIFIED (116/116 tests; desktop/tablet/mobile verified).**
  - Step 4 (`OrdersPage` redesign — header & mobile sticky-topbar clearance, scoped responsive filter grid preserving native `<select>`, `Clear filters`, `badge-group` alignment, `Open PDF` secondary vs `Mark delivered` primary hierarchy): **IMPLEMENTED (117/117 tests, typecheck, lint, build & mock exclusion passed; pass-1 browser screenshots captured; post-tweak re-screenshot timed out).**
  - Step 5 (Block 2 — Inventory, Product Forms & CSV Import): **DONE & VERIFIED (127/127 tests, build, mock exclusion, browser-verified at `1280×800`, `768×1024`, `360×780`).**
  - Step 6 (Block 3 — Customers, Khata & Customer Import): **DONE & VERIFIED (130/130 tests, build, mock exclusion, browser-verified at `1280×800`, `768×1024`, `360×780`).**
  - Step 7 (Block 4 — Reports & Charts): **DONE & VERIFIED (130/130 tests, build, mock exclusion, browser-verified at `1280×800`, `768×1024`, `360×780`).**
  - Step 8 (Block 5 — Full Regression, Final Verification & Handover): **DONE & VERIFIED (22/22 files, 130/130 tests, typecheck, lint, build, mock exclusion, and full browser regression across `/login`, `/orders`, `/inventory`, `/customers`, `/customers/2`, and `/reports` at `1280×800`, `768×1024`, `360×780`).**
- Week 5 (`Clean finish`): resolve trial bugs from bug board, harden loading/error states across every screen, verify mobile/tablet/desktop browser rendering and screen-reader behavior.
- Week 6 (`Demo view`): verify fixed click-path through demo shop, finalize `README.md` runbook, perform demo dry runs with Hannan.

