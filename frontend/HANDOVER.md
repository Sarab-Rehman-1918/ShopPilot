# HANDOVER.md

- **Current version**: `v0.5.1` (2026-12-21).
- **Verified checks**: `typecheck` passed, `lint` passed, `npm test` passed (**21 test files, 115/115 tests, 0 failed**), `npm run build` passed (`check-no-mocks.mjs`: no mock code in `dist/`). *(Historical Week 4 baseline: 99 tests passed.)*
- **Live verification**: **Read-only GET workflows live-verified** in Chrome against Hannan's shared test server (`ABC Traders (DEMO)`): auth/me, orders list + PDF blob GET, inventory list/search/filters/pagination/`Clear filters` + edit GET load, customers list/search/detail/formatted consent + Khata ledger, and all 4 report GET endpoints (`5/5` polish checks, `14/14` GET calls HTTP `200`, `0` JS console errors).
- **Not live-verified (mock-tested only)**: all write operations (`POST /products`, `PATCH /products/{id}`, `POST /products/import`, `POST /customers`, `POST /customers/import`, `POST /bills/{id}/deliver`) and WhatsApp reminder trigger (`GET /customers/{id}/reminder-link`). Do not run writes on shared demo data without explicit approval.
- **Open integration risks (no code changes made)**: `RISK-LIVE-3` (HTTP 401 vs 403 session-expiry handling) and `RISK-LIVE-4` (FastAPI `{detail: [...]}` 422 response compatibility). Both remain tracked in `BUG_REGISTER.md` (Block C not started).
- **Live mode**: `npm run dev:live` (copy `.env.live.example` to `.env.live`, excluded from Git/ZIP). Pins port `5173`.
- **Permissions (DEC-041)**: only listed read-only GETs; no writes, no `/jobs/{name}`, no `reset-demo`.
- **Read first**: `PROJECT_STATUS.md`, `TEST_REPORT.md`, `BUG_REGISTER.md`, `CHANGELOG.md`, `docs/TEAM_REQUIREMENTS_REGISTER.md`.
- **Branch/commit**: none (no `.git`).
