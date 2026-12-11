# Feature Implementation Matrix

**As of:** 2026-12-11. Status reflects repository review and executed checks, not marketing claims. A build/test for a related layer does not prove the hosted feature.

Allowed statuses: **WORKING / PARTIALLY WORKING / BROKEN / NOT IMPLEMENTED / BLOCKED BY EXTERNAL DEPENDENCY / NOT VERIFIED**.

| Capability | Status | Evidence / limitation | Acceptance still required |
|---|---|---|---|
| Vercel production deployment existence | PARTIALLY WORKING | Connected Vercel metadata reports `READY` production deployment of merged commit `6d92cc1`, project `bot`, aliases include `bot-phi-blond.vercel.app`. Current frontend fetch returns HTTP 500. | Fix runtime, then production frontend/API smoke and deploy SHA verification. |
| Frontend rendering | BROKEN | Production page response HTTP 500, dashboard content has blank status/latest-round fields. | Frontend and API health through deployed alias, browser checks for empty/error states. |
| API availability | BROKEN | `/api/health` fetch failed; Vercel project env list empty and backend defaults to SQLite rejected under `VERCEL=1`. No live stack trace retrieved. | Structured health/readiness, real DB check, all-route smoke after safe deployment. |
| Local backend API/tests | PARTIALLY WORKING | Existing tests use SQLite and legacy model/auth paths; historical PR CI passed 21 backend tests. This is not production schema evidence. | Current branch full test suite and Supabase-compatible integration suite. |
| Supabase project services | PARTIALLY WORKING | Supabase reports BOT project active/healthy for DB/Auth/REST; all ten app tables empty at inspection. Auth redirect now configured for production but no auth journey tested. | Live authenticated read/write, recovery/backup test and test-user lifecycle. |
| Backend persistence against BOT schema | BROKEN | Local SQLAlchemy models use legacy table names/IDs; BOT uses UUID normalized schema. | Table-by-table mapping and isolated Postgres integration tests. |
| Supabase RLS policies | NOT VERIFIED | RLS enabled on all ten tables, FORCE RLS false; nine policies inventoried. Policy catalog inspection is not behavior proof. | Two-user and anon policy tests for all tables and SQL grants. |
| Supabase Auth | PARTIALLY WORKING | Auth config readback has production site URL + localhost allowlist; signup/email enabled; SMTP host unset. No live flow executed. | Confirmation, recovery, signout, expiration and redirect tests. |
| Legacy app auth integration | BROKEN | Supabase login and application username/password JWT are separate; frontend API uses localStorage token; route-level authorization inconsistent. | Unified token and route authorization suite. |
| Monitoring/real data ingestion | BLOCKED BY EXTERNAL DEPENDENCY | `authorized_api` is placeholder; no authorized documented source. `simulated` produces synthetic rounds and `import` is passive. | Authorized source docs/adapter; no fake-to-live substitution. |
| Persistent worker and heartbeat | NOT IMPLEMENTED | Vercel intentionally skips long-running tasks; no persistent worker/hosted recovery proven. | Deploy worker outside request-scoped runtime with restart/replay tests. |
| Realtime | BLOCKED BY EXTERNAL DEPENDENCY | Tables are in publication but Supabase status reported `db_connected=false`, `replication_connected=false`; no subscription test. | Restore Realtime and verify authorized live event delivery. |
| WebSocket | BROKEN | Current in-process socket has no auth/backplane; browser URL defaults empty; request-scoped server cannot provide persistent service. | Use tested Supabase Realtime or persistent authenticated socket service. |
| Fairness commitment check | PARTIALLY WORKING | Edge Function compares SHA-256 seed commitment and returns `INSUFFICIENT_DATA` on match. This establishes commitment equality only. | Known commitment tests and ensure no seed leakage. |
| Fairness crash-outcome verification | BLOCKED BY EXTERNAL DEPENDENCY | Official formula, seed protocol and independent vectors unavailable; legacy heuristic tests are not valid evidence. | Official spec plus independent vectors, tamper cases and authorization tests. |
| Historical simulation | PARTIALLY WORKING | Strategy simulator exists and legacy SQLite tests cover candidate behavior. Stored mode may fallback to synthetic outcomes; persistence/ownership against hosted schema unproven. | Explicit datasets, no silent fallback, Decimal ledger, persistence, deterministic replay. |
| Risk controls | PARTIALLY WORKING | Risk manager enforces local simulation bounds; process memory and settings overrides are not durable. Real-money mode guarded false. | Persisted atomic controls, restart/concurrency tests. Keep real money disabled. |
| Analytics | PARTIALLY WORKING | Legacy aggregate routes exist; no hosted DB compatibility or production results proven. | Owner-scoped queries, filters/pagination, deployed response and load tests. |
| Rate limiting | BROKEN | Per-process in-memory limiter does not share state across serverless instances. | Distributed/platform limits and concurrency verification. |
| Audit/logging/alerts | PARTIALLY WORKING | In-process monitoring events/logging exist; runtime errors are swallowed in publisher; external alert/recovery not verified. | Structured centralized logs, redaction, alert tests and retention review. |
| Backup/restore | NOT VERIFIED | No restore drill or production backup evidence collected. | Documented backup plus isolated restore and reconciliation. |
| Security | PARTIALLY WORKING | Real-money flag defaults false; hosted RLS enabled. Multiple auth paths, unauthenticated routes, seed-list disclosure in legacy route, memory rate limiting and header gaps remain. | Resolve P0/P1 audit findings; access-control, secrets and dependency scans. |
| Real-money execution | BLOCKED BY EXTERNAL DEPENDENCY | No documented authorized operator integration; guard must remain disabled. | Independent authorization, security review and operator approval; outside current delivery. |
