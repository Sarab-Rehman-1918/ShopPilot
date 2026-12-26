# API_INTEGRATION.md
Source: Ali's Week 1 handover v1.0 (docx), `docs/contract/shoppilot_api.yaml` v0.1.0, `endpoints.json` (41 ops / 34 paths), 60 sample JSON files. Checked: all 41 ops match across yaml and endpoints.json; every referenced sample exists; all 60 samples parse. Backend code is pending, so live endpoints remain unverified against FastAPI.

## Conventions (documented)
- Base path `/api/v1`. Bearer JWT on every call except `POST /auth/login` and `GET /health`. Shop comes from the token.
- Money: JSON number in rupees, <=2 decimals, tax included. Display only; no client arithmetic on money.
- Dates: ISO 8601 with `+05:00`. IDs: integers. `stock_qty` `null` = never counted.
- Lists: `page` (from 1), `page_size` (default 20, max 100) -> `{items, page, page_size, total}`. `/categories`, `/brands`, `/reports/*`, and `/customers/{id}/khata` are not paged.
- Errors: `{"error":{"code","message","details"}}`. Statuses used: `401 not_logged_in`, `403`, `404 not_found`, `409 conflict`, `422 invalid_data`.
- Units: `piece`, `set`, `pair`, `box`, `dozen`, `metre`, `job`. Phones: `+92` followed by 10 digits (users); customers international `+92`.

## Screen -> endpoint matrix
Class: A = documented + sample; B = documented, sample missing/ambiguous.
| Screen (WBS task) | Endpoints | Class | Implementation Status | Notes |
|---|---|---|---|---|
| Login (W2) | `POST /auth/login`, `GET /auth/me` | A | Implemented & tested | Login body `{phone,password}`; `token_type` bearer; `expires_in` 604800. Client-side logout only. `/auth/me` rehydrates after refresh. |
| Orders board (W2) | `GET /bills`, `GET /bills/{id}/pdf`, `POST /bills/{id}/deliver` | A (list, deliver); B (pdf: binary, no sample) | Implemented & tested | Filters: `status`, `payment_status`, `delivered`, `customer_id`, `from`, `to`, `search`. PDF fetches with bearer header into a blob URL (popup + download fallback). |
| Inventory list (W2) | `GET /products`, `GET /categories` | A | Implemented & tested | Search + `category_id` + `stock_status` filters; distinct badges for `ok`, `low`, `out`, `unknown`, `not_tracked`. |
| Product forms (W3) | `GET /brands`, `POST /products` (201/409/422), `GET + PATCH /products/{id}`, `POST /products/import` | A (create, get, patch, import dry-run); B (import live run, 422 field errors) | Implemented & tested | Create sends `category_id`, `brand_id`, `model`, `variant`, `display_name`, `unit`, `retail_price`, `tax_rate_pct`, optional `specs`, `low_stock_threshold`, `track_serial`, `aliases`. Edit patches `retail_price`, `price_list_date`, `low_stock_threshold`, `aliases`. Stock is never set here. Import sends `multipart/form-data` field `file` with `?dry_run=true|false`. |
| Customers list + add + import (W3) | `GET /customers`, `POST /customers` (201/409/422), `POST /customers/import` | A | Implemented & tested | Filters: `search`, `customer_type`, `has_balance`. Create sends `consent: {status: "opted_in", method: "dashboard"}` only if checkbox explicitly checked (DEC-016). Import accepts `.csv` or `.vcf` with `?dry_run=true|false`. |
| Customer detail + khata + reminder (W3) | `GET /customers/{id}`, `GET /customers/{id}/khata`, `GET /customers/{id}/reminder-link` | A; B (reminder 409 case undocumented) | Implemented & tested | Khata supports optional `from`/`to` (`YYYY-MM-DD`). Reminder opens server-returned `wa_me_link` directly after `https://wa.me/` validation, never rebuilding it on client. |
| Sales reports (W4) | `GET /reports/summary`, `/sales-by-day`, `/top-products`, `/unpaid` | A | Not implemented (W4) | Scheduled for Week 4 (can be built against sample fixtures). |
| Live data switch (W4) | All of the above | n/a | Not implemented (W4) | Pending test server base URL, CORS, and live test credentials (`REQ-API-001`, `REQ-ENV-001`, `REQ-AUTH-001` in `docs/TEAM_REQUIREMENTS_REGISTER.md`). |

## Not building (endpoint exists, not in WBS scope unless approved)
`PATCH /shop`, `POST /bills/{id}/payments`, `POST /customers/{id}/payments`, `POST /bills/{id}/cancel`, `PATCH /bills/{id}`, `GET+POST /products/{id}/stock-movements`, `GET /alerts/low-stock`, `PATCH /customers/{id}`, `POST /customers/{id}/consents`, `GET /messages/usage`, `GET /health` (Hannan).

## Discrepancies and gaps (do not guess)
1. YAML schemas are bare `{type: object}` on all 40 JSON responses and every request body. Types are hand-written in `src/api/schemas.ts` and validated against all sample JSON files in `src/api/contract.test.ts`.
2. Import error `column` labels in samples (`"Retail price incl. tax (Rs)"`, `"Model"`, `"Unit"`) differ from snake_case columns proposed in docx section 15. Client CSV pre-checks handle both common header styles (`retail_price` and `Retail price incl. tax (Rs)`); server `dry_run=true` remains authoritative.
3. 422 sample has no field-level `details` shape: server 422 responses render the server's safe summary message in `role="alert"`.
4. `customer_reminder_link` sample: `text` says `ABC Traders / Rs 22,560` while encoded `wa_me_link` says `Demo Electronics / Rs 21,483`. Shape is valid; frontend opens `wa_me_link` as given.
5. `products` `low_stock_filter` example returns `low` AND `out` items: meaning of `stock_status=low` on live backend remains to be confirmed (D-006).
6. `alerts_low_stock`: `counts.unknown=1` without the unknown item in `items` (out of WBS scope).
7. Spec values (`capacity_ton`, `inverter`, `type`, etc.) have no formal schema per key. Product create form renders optional inputs from `category.spec_keys` and coerces `true`/`false`/numbers safely.
8. `GET /bills/{id}/pdf` behaviour on draft/sent bills is unknown until live backend is tested (D-015).
9. Seeded categories are appliances plus Accessory/Small Appliance vs Hall Road catalogue items (cross-team mismatch, not frontend to alter).

## Mock layer (MSW v2)
Status: **LOCALLY VERIFIED** in Vitest via `msw/node` (`src/mocks/handlers.test.ts`, 9 tests); browser dev worker (`src/mocks/browser.ts`) authored, not interactively run in a browser here.
- Handlers (`src/mocks/handlers.ts`) cover Week 2 + Week 3 endpoints: `POST /auth/login`, `GET /auth/me`, `GET /categories`, `GET /brands`, `GET /products`, `GET /products/:id`, `POST /products`, `PATCH /products/:id`, `POST /products/import`, `GET /bills`, `POST /bills/:id/deliver`, `GET /bills/:id/pdf`, `GET /customers`, `POST /customers`, `POST /customers/import`, `GET /customers/:id`, `GET /customers/:id/khata`, `GET /customers/:id/reminder-link`.
- Unimplemented Week 4 endpoints (`/reports/*`, etc.) return `501 mock_not_implemented`.
- **MOCK-ONLY behaviors** (not backend truth):
  - Filtering (`search`, `category_id`, `stock_status`, `status`, `payment_status`, `delivered`, `customer_type`, `has_balance`, `from`, `to`) is simulated in-memory without pagination slicing.
  - `POST /products`, `PATCH /products/:id`, and `POST /customers` mutate per-session in-memory Maps initialized from the unmodified fixtures.
  - `POST /products/import` and `POST /customers/import` return the sample import error payloads with `dry_run` set to the query parameter value.
  - `GET /customers/:id/khata` returns `customer_khata_response.json` for customer 1, a synthetic unpaid Bill 2 ledger row for customer 2, and empty entries for customer 3 or newly added customers.
  - `GET /customers/:id/reminder-link` returns `customer_reminder_link_response.json` for customer 2, synthetic `wa.me` links for other customers with phone and positive balance, and `409 conflict` if missing phone or zero balance.
  - `bill 2` starts undelivered (`is_delivered: false`) so `Mark delivered` can be exercised once; PDF returns minimal valid placeholder `%PDF-1.1` bytes.
- Production exclusion: `src/mocks/browser.ts` is imported only inside `if (import.meta.env.DEV && mode.kind === 'mock')` in `src/main.tsx`, `mock-public/` is separate from `public/`, and `scripts/check-no-mocks.mjs` fails `npm run build` if any mock strings reach `dist/`.


## Reports (Week 4)
Endpoints used (all documented, with samples): `GET /reports/summary?period=today|week|month`, `GET /reports/sales-by-day?from&to`, `GET /reports/top-products?from&to`, `GET /reports/unpaid`. `limit` on top-products is not exposed.
- Displayed values are the server's, verbatim: no totals, ratios or balances are calculated. The only arithmetic is chart bar height (value / largest value), which is display scaling.
- The period and date range shown to the user are the `period`, `from`, `to` fields the server returns.
- "Weekly" figures = `summary?period=week` headline numbers (DEC-015). There is no weekly series endpoint.
- Date inputs send `YYYY-MM-DD`. Not confirmed for these endpoints (REQ-CONTRACT-005).
- Mock-only: the four handlers return the samples unchanged for any period/from/to, so changes are visible in the request but not in the mock data.
- Open: what "week" and "month" mean, default ranges when from/to are omitted, whether `sales_total` counts confirmed bills only (REQ-CONTRACT-005).


## OpenAPI 0.4.0 comparison (2026-12-19; offline)
Spec saved at `docs/contract/openapi_0.4.0.json` (details: `docs/OPENAPI_DISCREPANCY_REPORT.md`). Findings that change or confirm this file:
- 41 operations, bearer auth everywhere except `/health`, `/auth/login`, `/jobs/{name}`. One new operation (`/jobs/{name}`, never called); `/messages/usage` is not in the spec.
- **Response schemas are empty for every JSON success response**, so response shapes remain sample-based and unverified against the live server.
- Date parameters are `format: date` (`YYYY-MM-DD`) on bills, khata and reports. Whether `to` is inclusive is still unknown.
- `POST /customers` accepts `business_name` (and `discount_pct`, `credit_limit`, `notes`, not exposed).
- `POST /customers/import` has a `consent` query parameter (default false). The dashboard does not send it today; DEC-034 defines when it will.
- `PATCH /products/{id}` accepts `stock_qty`; not exposed (DEC-035).
- 422 is declared as FastAPI `HTTPValidationError`; Ali's samples use `{error:{...}}`; the client will accept both (DEC-033). No 401/403/404/409 bodies are described by the spec.
- The 401-versus-403 behavior for a missing or invalid token is unknown until the read-only probe.

## Live backend (reported 2026-12-19; not verified)
Hannan reports a deployed test server (backend 0.4.0, 41 endpoints working, `/messages/usage` not ready, demo data, bot and AI not deployed). Our contract baseline is still `shoppilot_api.yaml` v0.1.0 with 60 samples; Ali's repository documents a v1.3 contract with 62 samples. No comparison has been made yet: it starts when the live OpenAPI file is available (Phase 2 Step 2).
- **DISC-001 (login phone):** the contract, YAML examples and `auth_login_request.json` use `+923000000001`; Hannan supplied `0300-0000001` for the same demo account. The contract does not say whether the local form is accepted. The frontend sends the phone as typed; no normalisation until the accepted format is established.
- Ali's and Sarab's clarifications (CSV headers and import behavior, 422 structure, consent, reminder-link and delivery errors, report periods and date filters, product stock and import behavior, VCF limits, bot workflow limits) are recorded as received. Their exact wording has not yet been transcribed into this file; any code or fixture change they imply is part of Phase 2 Step 2, not made here.
