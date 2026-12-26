# DEPENDENCY_REGISTER.md

> **Authoritative Register:** `docs/TEAM_REQUIREMENTS_REGISTER.md` is now the centralized, continuously updated register for all external dependencies, clarifications, credentials, deployment info, and teammate requests. Legacy `D-0xx` IDs below are preserved for historical continuity and mapped directly to `REQ-*` IDs.

## Resolved
- `D-001` -> `REQ-CONTRACT-001`: API list and 60 sample JSON files (v0.1.0 baseline) — **Verified**.
- `D-005` -> `REQ-AUTH-002`: Auth mechanism (bearer JWT, 7 days, client-side logout, `/auth/me` restore) — **Verified**.
- `D-008`: Reminder text and `wa_me_link` are built by the backend — **Verified**.
- `D-011` / `D-018`: local npm dependencies installed; historical Week 4 baseline passed (99 tests), updated `v0.5.1` suite passed (`115/115` tests, typecheck, lint, build) — **Verified**.
- `D-012` -> `REQ-CSV-001` / `REQ-CSV-002`: CSV headers and import behavior supplied by Ali (2026-12-19); transcription pending.
- `D-013` -> `REQ-BIZ-001`: consent supplied by Ali and Sarab (2026-12-19).
- `D-017` -> `REQ-BIZ-002`: 409 conditions (deliver, reminder) supplied by Ali (2026-12-19).
- `D-019` -> `REQ-ENV-002`: inline SVG chart built (DEC-025).
- Part of `D-006` (422 structure) and `D-020` (report periods, date filtering): supplied by Ali (2026-12-19).
- `business_name` accepted by `POST /customers` (spec, 2026-12-19); owner closed stock-editing scope (DEC-035) — **Resolved**.

## Open (mapped to `docs/TEAM_REQUIREMENTS_REGISTER.md`)
| Legacy ID | Mapped ID | Question / Requirement | Owner | Status | Needed |
|---|---|---|---|---|---|
| D-002 | `REQ-API-001`, `REQ-ENV-001` | Base URL, docs URL, CORS for `localhost:5173` verified via read-only smoke test. Deployed dashboard origin later. | Hannan | Read-only live-verified (`localhost:5173`) / deployed origin Needed Later | deployment |
| D-021 | `REQ-API-003` | Live `openapi.json` file (backend 0.4.0) | Shahwaiz | **Resolved** (`docs/contract/openapi_0.4.0.json` saved and compared offline) | done |
| D-022 | DISC-001 | Accepted login phone format (`+923000000001` vs `0300-0000001`) | Ali / Hannan | **Open discrepancy** | Phase 2 live walkthrough |
| D-003 | `REQ-API-002` | Live report endpoints verified against sample shapes (GET only) | Ali | Read-only live-verified (2026-12-21) | done (GET) |
| D-004 | `REQ-DEMO-001` | `reset_demo.py` & demo click-path alignment | Ali / Hannan | Needed Later | W6 |
| D-006 | `REQ-CONTRACT-002`, `REQ-CONTRACT-004` | `specs` value types; `stock_status=low` semantics | Ali | Needed Later | Phase 2 Step 2 |
| D-007 / D-014 | `REQ-HOST-001` | Azure Static Web Apps token and CI | Hannan / Sarab | Blocked (credentials) | deployment |
| D-009 | `REQ-HOST-001` | Production dashboard deployment owner | Hannan / Sarab | Needed Later | W5 |
| D-010 | `REQ-TEST-001` | Test plan sheet and bug board access | Hannan | Needed Later | W5 |
| D-015 / D-016 | `REQ-CONTRACT-003` | `GET /bills/{id}/pdf` for draft/sent bills; `from`/`to` on `GET /bills` | Ali / Hannan | Needed Later | Phase 2 probe |
| D-020 | `REQ-CONTRACT-005` | What `sales_total` counts | Ali | Needed Later (Low) | Phase 2 |
| D-023 | `REQ-AUTH-001` | Second shop account for isolation check | Ali / Hannan | Needed Later | Phase 2 |
| D-024 | `REQ-CONTRACT-006` | Live 422 body shape (`RISK-LIVE-4`); 401 vs 403 for missing/invalid token (`RISK-LIVE-3`) (U1, U2) | Shahwaiz (read-only probe) | **Open** (Block C not started) | Block C |
| D-025 | `REQ-CONTRACT-006` | Import consent semantics for the `consent` query parameter on customer import | Ali (clarification already supplied, text not in project) | Open (transcription) | consent block |
