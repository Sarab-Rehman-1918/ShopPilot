# DECISIONS.md
Current decisions only. Unresolved backend questions live in `DEPENDENCY_REGISTER.md`.

## Scope and process
- DEC-001 The WBS is the scope and schedule source of truth; the proposal is context only.
- DEC-002 This is an independent, standalone, portable frontend project.
- DEC-003 Features are added only when the WBS requires them; an endpoint existing is not a reason. Excluded: `PATCH /shop`, bill payments, khata payments, cancel bill, `PATCH` bill, stock movements (`GET/POST`), `GET /alerts/low-stock`, `PATCH` customer, `POST` consents, `/messages/usage`.
- DEC-004 Documented-but-unimplemented endpoints are built against isolated MSW mocks (DEC-019).

## Stack
- DEC-005 TypeScript, Vite SPA, React Router, TanStack Query, Zod, plain CSS with tokens, English UI with strings in `src/strings/en.ts`. Zero-dependency Zod form validation and a small RFC-4180 CSV + vCard preview helper (`src/lib/csv.ts`) were implemented for Week 3 rather than adding `react-hook-form` or `papaparse` offline. `recharts` (or accessible SVG chart) remains scheduled for Week 4 Sales Reports.
- DEC-006 API types are hand-written from the samples (the YAML has no field schemas). `src/api/contract.test.ts` checks every sample used. Server responses are parsed at the boundary; a mismatch shows an error, never bad data.

## Authentication
- DEC-007 Bearer token in `sessionStorage` behind `src/features/auth/sessionStorageAdapter.ts`. Survives refresh, lost when the tab closes, readable by injected scripts (XSS). Mitigations: CSP header, no raw HTML rendering, token never logged or shown, cleared on sign-out and any 401, query cache cleared on sign-out.
- DEC-008 Logout is client-side only (no logout endpoint exists). Session is restored through `GET /auth/me`.

## Screens
- DEC-009 Orders board shows bill status, payment status and delivery as three separate badges; the WBS words "paid" and "delivered" are not bill statuses.
- DEC-010 Open PDF fetches with the bearer header and opens a blob URL (popup with `opener = null` and `<a download>` fallback if popup blocked). Offered on every row; a refusal or non-PDF response shows the error and closes the blank window.
- DEC-011 Mark delivered is offered only when status is confirmed and the bill is not delivered. The server decides; its 409 message is shown.
- DEC-012 Only documented list filters are sent: `search`, `status`, `payment_status`, `delivered`, `from`, `to`, `page`, `page_size` (orders); `search`, `category_id`, `stock_status`, `page`, `page_size` (inventory); `search`, `customer_type`, `has_balance`, `page`, `page_size` (customers); `from`, `to` (khata). Date inputs send `YYYY-MM-DD`.
- DEC-013 Inventory stock text comes from `stock_status`: "Not counted yet" (`unknown`) differs from "Out of stock" (`out`, 0) and "Not tracked" (`not_tracked`, services).
- DEC-014 Lists are one real table at 768px+ and stacked cards below, from the same column definition.
- DEC-015 Weekly sales (Week 4): daily chart from `sales-by-day` plus weekly headline numbers from `summary?period=week`; no client regrouping.

## Consent, stock, CSV, and reminders (Week 3)
- DEC-016 Consent: send `consent: { status: "opted_in", method: "dashboard" }` on `POST /customers` only when the shopkeeper explicitly checks the consent confirmation box; never default it to `opted_in`.
- DEC-017 No confirmed in-scope way exists to set stock for a dashboard-created product. It stays "Not counted yet", and the UI says so explicitly on both add and edit forms.
- DEC-018 CSV validation is authoritative on the server (`dry_run=true`). The client checks file type/size, previews rows safely, and blocks live import (`dry_run=false`) on product CSVs if obvious bad prices (`<= 0`) or missing/invalid units are detected locally.
- DEC-023 WhatsApp reminder links: the frontend fetches `GET /customers/{id}/reminder-link` on tap, verifies the `wa_me_link` uses `https://wa.me/`, opens the exact link given by the server (never rebuilding it on the client), and displays the server's text message + a direct fallback link.

## Delivery and testing
- DEC-019 Mocks use MSW v2 (`src/mocks/handlers.ts`, `src/mocks/browser.ts`). Handlers are excluded from production by a static `import.meta.env.DEV` guard, a worker kept out of `public/`, and `scripts/check-no-mocks.mjs`.
- DEC-021 Mock vs live is explicit: mocks run only with `VITE_ENABLE_MOCKS === "true"` in development (`npm run dev:mock`). `npm run dev` is live. `src/lib/mode.ts` decides and `ModeBadge` displays it.
- DEC-022 Errors: non-JSON replies, network failures, contract mismatches and HTTP errors each get a specific message with error code and HTTP status (`src/lib/errors.ts`). Never shown: response bodies, tokens, passwords, field values.
- DEC-024 Test tooling bridges: `src/test/vitest-axe.d.ts` bridges `vitest-axe@0.1.0` matchers to Vitest 2's `declare module 'vitest'`; `src/test/setup.ts` stubs `HTMLCanvasElement.prototype.getContext = () => null` to suppress jsdom canvas stderr noise during `axe` without disabling any `axe` rules; React Router v6 future flags (`v7_startTransition`, `v7_relativeSplatPath`) are enabled in `BrowserRouter` and `MemoryRouter`.
- DEC-020 Azure preview and CI are a separate deliverable pending credentials; no secrets in the repository.

## Open, needs approval
- Opening stock: add one "Set opening count" action (single POST, no history screen)? Not built.

- DEC-025 Sales reports use an inline SVG bar chart with a "Table view" toggle (aria-pressed) and no chart library; this supersedes the recharts mention in DEC-005. Reason: zero new dependencies, and exact values are always available as a table.
- DEC-026 Report figures are shown exactly as supplied. Chart bar height is the only computed value (display scaling). Period and range labels come from the response.
- DEC-027 The date range applies only to sales-by-day and top-products (the endpoints that document from/to). A From date later than the To date is blocked in the form; the server stays authoritative otherwise.
- DEC-028 MSW report handlers return the unchanged sample for every query (mock-only).
- DEC-029 Verification vocabulary: "tested locally (mocks)", "live-verified" and "browser-verified" are separate claims. Passing the user-run suite never implies live verification. (Recorded 2026-12-19.)
- DEC-030 DISC-001: the login phone is sent exactly as typed. No normalisation (`0300-...` to `+92...` or the reverse) until the accepted format is established. Contract format: `+923000000001`; Hannan wrote `0300-0000001`.
- DEC-031 Live integration rules: no live write operations without explicit approval; no invented or dummy data; unsupported bot features stay sample-based (MSW); mock mode and `.env.mock` are preserved; credentials and tokens are never logged or committed.
- DEC-032 Phase 2 Step 1 is documentation only. No application code or configuration changed.
- DEC-033 (C1, 2026-12-19) The HTTP client will parse both error shapes: FastAPI `{detail:[{loc,msg,type,input,ctx}]}` and Ali's `{error:{code,message,details}}`. The `input` property is never displayed, logged or stored. Implementation: Block C.
- DEC-034 (C2, 2026-12-19) Consent stays explicit. For `POST /customers/import` the spec has a `consent` query parameter (default false). The UI will send it only when the shopkeeper ticks an unchecked-by-default confirmation that the contacts agreed to WhatsApp bills (CSV and VCF alike). No silent opt-in. Implementation: not in Blocks A-C; a later small block.
- DEC-035 (C3, 2026-12-19) No stock editing on the product edit form, although `PATCH /products/{id}` accepts `stock_qty`. Clarifies DEC-017: the backend does offer a way to set stock, but exposing it is outside the current frontend scope. REQ-BIZ-003 closed.
- DEC-036 (C4, 2026-12-19) `POST /customers` accepts `business_name` (confirmed by `CustomerIn`). `discount_pct`, `credit_limit` and `notes` are also accepted but not exposed (not in the WBS).
- DEC-037 (C5, 2026-12-19) PDF opening is kept as built; it is verified in browser testing (a "browser-verified" claim, separate from tests).
- DEC-038 (C6-C7, 2026-12-19) Bot-dependent workflows (orders, draft bills, invoice send/confirm, payment screenshots, order-status changes) stay sample-based. Bot samples are not edited to match the newer spec.
- DEC-039 (C8, 2026-12-19) `POST /jobs/{name}` (public, `x-jobs-secret`), including `reset-demo`, is never invoked.
- DEC-040 (C9, 2026-12-19) Login phones are not normalised without evidence (reaffirms DEC-030). The spec only requires 7-20 characters.
- DEC-041 (2026-12-19) Live verification permissions. Allowed once live mode is configured: `GET /health`; `GET /auth/me` without a token; invalid-query GETs on read-only endpoints; authenticated GETs the dashboard uses, after Shahwaiz explicitly supplies login credentials. Not allowed: imports, creates, edits, payments, bill delivery, demo reset, or any data-changing operation. Credentials and tokens are never written to files or logs.
- DEC-042 (2026-12-19) Live development uses `npm run dev:live` = `vite --mode live --port 5173 --strictPort`, which loads `.env.live` (Git-ignored). The committed template is `.env.live.example`. Port 5173 is pinned because it is the only origin Hannan confirmed for CORS. `.env.mock` is untouched (guarded by a byte-exact test).
- DEC-043 (2026-12-19) `VITE_API_ENVIRONMENT=test` (set only in the live files) makes the UI show "Shared test server with demo data, not production." next to the mode label on the login page and top bar. A production build without that variable shows no such notice.
- DEC-044 (2026-12-19) One API-base rule, `resolveApiBase` in `src/lib/mode.ts`, is used by both the HTTP client and the mode label (trims, drops trailing slashes, empty means `/api/v1`). Env files never contain credentials, tokens or logins.
