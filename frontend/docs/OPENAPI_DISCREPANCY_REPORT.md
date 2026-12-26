# OPENAPI_DISCREPANCY_REPORT.md
**Status: ACCEPTED by Shahwaiz, 2026-12-19. Phase 2 Step 2 complete.** The spec is stored at `docs/contract/openapi_0.4.0.json`.

## Approved decisions
| Item | Decision | Where recorded | Implementation |
|---|---|---|---|
| C1 | Parse both FastAPI `HTTPValidationError` and Ali's `{error:{...}}`. Never display or log `input`. | DEC-033 | Block C (not yet done) |
| C2 | Explicit consent only. Import consent defaults to off and is enabled only when the shopkeeper confirms the contacts agreed (CSV and VCF). Never silently opt in. | DEC-034 | Not in Blocks A-C; proposed as a later small block |
| C3 | No stock editing on the product edit form. | DEC-035 | None (scope preserved) |
| C4 | `business_name` is accepted by the backend. | DEC-036 | Documentation only |
| C5 | Keep PDF; verify during browser testing. | DEC-037 | Browser test |
| C6-C7 | Bot-dependent workflows stay sample-based. | DEC-038 | None |
| C8 | Never invoke `/jobs/{name}`, including `reset-demo`. | DEC-039 | None |
| C9 | No login-phone normalisation without evidence. | DEC-040 (reaffirms DEC-030) | None |

## Still unresolved (uncertain items U1-U14 below)
Nothing here is live-verified. Read-only GET checks are permitted once live mode exists (Block B); write-class checks (U3 login attempts, U9, U10, U14) are not approved. See the verification checklist in `docs/TEAM_REQUIREMENTS_REGISTER.md`.
Phase 2, Step 2. Backend 0.4.0 `openapi.json` (supplied by Shahwaiz) compared offline with the Week 4 frontend, `docs/contract/shoppilot_api.yaml` v0.1.0, the 60 samples and the register.
**Method and limits:** read-only, offline. No live call of any kind was made. No POST/PATCH was invoked, and `/jobs/{name}` (including `reset-demo`) was never touched. No application code or configuration was changed.
**Severity:** High = likely to break or mislead a built feature against the live server. Medium = needs a decision or may degrade behavior. Low = informational/cosmetic.

## 1. What the spec contains (facts)
- OpenAPI 3.1, title "ShopPilot API", version **0.4.0**, `servers: [/api/v1]`, 34 paths, **41 operations**, 22 component schemas.
- Security: `HTTPBearer`. Every operation requires it except `GET /health`, `POST /auth/login` and `POST /jobs/{name}`.
- Versus our 41-operation contract: **one new** (`POST /jobs/{name}`) and **one gone** (`GET /messages/usage`, which Hannan reports as not ready).
- Request bodies are described (the YAML we had was blank). **All 40 JSON success responses have empty schemas** and `GET /bills/{id}/pdf` declares no content type. So **response compatibility cannot be verified from the spec**; it rests on the samples only.
- The only documented error shape is the standard FastAPI `HTTPValidationError` (`{detail:[{loc,msg,type,input?,ctx?}]}`) on 422. No 401, 403, 404 or 409 response is described anywhere.

## 2. Confirmed matches (no action)
- Method and path of all 22 operations the frontend uses.
- Query parameter names and types: products (`search, category_id, brand_id, stock_status, is_active, page, page_size`), customers (`search, customer_type enum regular|shop, has_balance`), bills (`status, payment_status, delivered, customer_id, from, to, search`), khata (`from, to`), reports (`period`; `from`, `to`; `limit` 1-50, default 10, not sent by us).
- Date parameters are `format: date`, so `YYYY-MM-DD` is correct (answers the date-format part of REQ-CONTRACT-003).
- Imports: multipart field `file`, query `dry_run` boolean default false. We send `dry_run=true|false`.
- Request payload keys: all 16 sample request files are within the spec's request schemas (one exception, below). Our product create/edit and customer create bodies use only fields the spec defines. Unit enum (`piece,set,pair,box,dozen,metre,job`), tax 0-100, low-stock >= 0, `customer_type`, and consent `opted_in` + `dashboard` all match.
- Bearer token is attached to every call; no code references `/jobs`.

## 3. Confirmed mismatches and new information
| # | Endpoint | Current frontend | OpenAPI | Sample / requirement | Mismatch or gap | Recommended correction | Severity |
|---|---|---|---|---|---|---|---|
| C1 | Any form (`POST/PATCH /products`, `POST /customers`, imports) | `http.ts` reads only `{error:{code,message,details}}`; any other body gives "HTTP 422" with code `unknown_error`; field errors are never mapped | 422 is `HTTPValidationError` `{detail:[{loc,msg,type,input,ctx}]}` | Ali's sample `{error:{code:"invalid_data",...}}`; Ali has supplied the 422 structure (text not in project) | The code cannot read the shape the spec declares. Which shape the live server returns is unknown (see U1). | Accept both shapes; build the message from `loc` + `msg`; map `loc` to field names; **never display or log `input`** (it can echo submitted values). | **High** |
| C2 | `POST /customers/import` | Sends `dry_run` only | Also has query `consent` (boolean, default false) | Our contract lacks it; Ali/Sarab consent clarifications (text not in project) | New parameter. It presumably marks imported customers as consenting. | Keep it unsent (no silent consent). Add an explicit, unchecked option only if Ali's consent text requires it. | Medium |
| C3 | `PATCH /products/{id}` | Edit form hides stock ("read-only notice"); sends price, price date, low-stock, aliases | `ProductPatch` accepts `stock_qty` (integer or null) | Contract said stock cannot change here; DEC-017; REQ-BIZ-003 (owner approval) | Contradicts our docs: stock **can** be set by PATCH. | No change until you decide. Update docs; if approved, a minimal stock field on the edit form. | Medium (decision) |
| C4 | `POST /customers` | Sends `business_name` (shop only), `consent` | `CustomerIn` also has `discount_pct, credit_limit, notes` | Register asked whether `business_name` is accepted | Resolved: accepted. The other three are available but not in the WBS. | Mark D-019/`business_name` question resolved. Do not add the others. | Low |
| C5 | `GET /bills/{id}/pdf` | Blob fetch, `Accept: application/pdf` | 200 with no declared content | No sample | Nothing to verify against. | Keep. Verify live (U6). | Low |
| C6 | `POST /bills/{id}/payments` | Not used (bot flow) | `BillPaymentIn` has no `status` field | `bill_payment_screenshot.request.json` includes `status` | Sample is out of step with the spec. | Keep bot samples as they are (sample-based). Note only. | Low |
| C7 | Bot/bills endpoints (`orders`, `draft-bill`, `bills PATCH`, `cancel`, shop settings) | Not used | Newer fields (e.g. `BillPatch.show_tax`, `CancelIn.refund_payments`, `OrderIn.from_phone`, `ShopPatch.payment_details`) | Older samples | Samples older than the spec. | None; remains sample-based per Sarab. | Low |
| C8 | `POST /jobs/{name}` | Not used | Public; header `x-jobs-secret`; includes `reset-demo` | Not in our contract | New operation. | Record as "never call"; optionally add a test that fails if source references `/jobs`. | Low (safety) |
| C9 | `POST /auth/login` | No length limits | `phone` 7-20 chars, `password` 1-72 chars, no pattern | DISC-001 | Both `+923000000001` (13) and `0300-0000001` (12) pass the schema. The spec does not say which the server accepts. | No normalisation (DEC-030). A password over 72 gives 422. | Low |

## 4. Uncertain items needing live read-only verification
"Read-only" means GET requests, or the unauthenticated calls named. Nothing below is run until you approve the probe (Step 4).
| # | Endpoint | Current frontend | OpenAPI | Sample / requirement | Uncertainty | Proposed read-only check | Severity |
|---|---|---|---|---|---|---|---|
| U1 | All, 422 | See C1 | `HTTPValidationError` | Ali's `error` shape | Real 422 body | e.g. `GET /products?page_size=abc` and `GET /reports/sales-by-day?from=notadate` (invalid query, no write) | **High** |
| U2 | All, auth failure | Signs out on **401 only** | No 401/403 described | Sample: 401 `not_logged_in` | FastAPI `HTTPBearer` can return **403** for a missing token. If so, an expired session would not sign the user out. | `GET /auth/me` with no token, then with a clearly invalid token (no credentials needed) | **High** |
| U3 | `POST /auth/login` | Sends phone as typed | Schema only | DISC-001 | Accepted phone form | Needs a login attempt (POST, not a data write) with each form, with your approval. Also read how phones are stored in `GET /customers` | Medium |
| U4 | All 15 GET operations used | Zod schemas from v0.1.0 samples | Empty response schemas | Samples | Missing or renamed fields, enum values or nullability would show "unexpected format" | GET each once and validate field names only | Medium |
| U5 | `GET /products?stock_status=low` | Sends `low`/`out`/`unknown`/`ok` | Free string | REQ-CONTRACT-004 | Does `low` include `out`? | Compare list results by status | Low |
| U6 | `GET /bills/{id}/pdf` | Offered on every row | No content type | REQ-CONTRACT-003 | PDF for draft and sent bills; headers | GET one PDF per status | Low |
| U7 | `from`/`to` (bills, khata, reports) | `YYYY-MM-DD` | `format: date` | Ali: report periods and date filtering (text not in project) | Is `to` inclusive? | Compare boundary dates | Low |
| U8 | `GET /reports/summary?period=` | `today|week|month` | Free string, default `today` | Ali's period definitions | Behaviour for other values | `?period=bogus` (read-only) | Low |
| U9 | `PATCH /products/{id}` blank fields | Sends `null` for blank low-stock and price date, and `[]` aliases | Nullable | None | "null" may mean "leave" or "clear" | Write test, so ask Ali or defer to an approved write test | Medium |
| U10 | Both imports | Real run sends `dry_run=false` | Default false | Ali's import behavior (text not in project) | Partial-error handling; row numbering | Dry-run is a POST: needs approval | Medium |
| U11 | Product CSV preview | `src/lib/csv.ts` guesses price header names | Form-data only | Ali's official headers (text not in project) | Heuristic may not match official headers | Reconcile against Ali's headers; server dry-run stays authoritative | Medium |
| U12 | Reminder and deliver 409 | Reminder disabled when no phone or zero balance | Nothing | Ali's error conditions (text not in project) | Our derived rule may differ from the server's | Compare with Ali's conditions; GET reminder-link per customer | Low |
| U13 | Lists | 20 per page | No `page_size` max | Docs said max 100 | Max unknown | Not needed | Low |
| U14 | `POST /customers` phone | Strips dashes; accepts 7-15 digits | No pattern | DISC-001 | Accepted format on create | Write test (approval) | Low |

## 5. Suggested order for fixes (not implemented)
1. C1 + U1 + U2: parser accepting both error shapes (never showing `input`), and 401/403 session handling. Verified by U1/U2 probes first.
2. Config and probe steps already planned (Steps 3-4).
3. Decisions needed from you: C2 (consent on import), C3 (`stock_qty` on edit), U9/U10 write tests.
4. Documentation: add the spec to `docs/contract/`, mark C4 resolved, record C3 and C8.
