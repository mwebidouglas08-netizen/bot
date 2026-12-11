# Production Remediation Plan

**Status:** staged plan; no production database, Vercel configuration or application data changed as part of this plan.
**Deployment gate:** keep the current deployment labeled **NOT READY** until gates A–F pass.

## Guardrails

1. Preserve current BOT Supabase project `lxczixbtysnqklocrqjk` in `eu-west-1`; verify identity before each hosted operation.
2. Do not add/drop/rename hosted tables or rewrite data without a reviewed additive migration, backup/restore plan, and post-change catalog/data comparison.
3. Do not put service-role keys, database passwords, or admin secrets into source, client-side environment variables, chat, or logs.
4. Do not enable generated rounds as live data. No operator integration without documented authorization and source/terms review.
5. Real-money operations remain disabled. No fairness outcome validation absent official specification and independent vectors.
6. Test locally and against isolated/staging resources before production; production writes require a narrowly scoped test record, cleanup/recovery plan and explicit approval.

## Gates and order

### A — Reproduce and instrument production startup (P0, current)
- Preserve evidence: deployed commit, Vercel build outcome, project env inventory (keys only), frontend/API status and timestamp.
- Add a safe, structured configuration/startup diagnostic that never logs values or secrets. Fail closed when required persistence is missing; return a clear health response if the app can start without a DB.
- Locally reproduce `VERCEL=1` with no `DATABASE_URL`; test documented behavior. A passing build alone is not acceptance.
- Identify exact runtime exception from authorized Vercel invocation logs if available. Do not add secrets or blindly configure a production URL.

**Exit:** API health request returns structured status; database readiness reflects a real query; logs identify cause without secrets. If required DB is not configured, health must report `degraded`/503 rather than an opaque 500.

### B — Align persistence with BOT schema (P0)
- Map every API read/write to the ten existing normalized tables and UUID/owner keys; retire legacy ORM paths only after equivalent integration tests.
- Use Supabase/Postgres server-only credentials in backend. Browser may use publishable/anon key only under verified RLS. Never expose service-role credentials.
- Decide which backend owns each table, document transaction boundaries, and create additive numbered migrations only for reviewed gaps. Preserve existing schema and zero-row baseline until validated.
- Add rollback/restore procedure, migration preflight (catalog diff), idempotence, and post-migration checks.

**Exit:** disposable Postgres integration suite passes; existing rows and catalog preserved; production read-only smoke test succeeds before any write; test write/read/delete is owner-scoped and recoverable.

### C — Unify identity and authorization (P0)
- Standardize on Supabase Auth access tokens/session cookies; remove legacy username/password JWT path only after compatibility tests and migration plan.
- Enforce auth on every sensitive API route; map trusted `auth.users.id` to profile role. Implement per-user ownership checks; admin actions require server-verified role.
- Verify RLS for `anon`, user A, user B, and privileged backend separately. Review grants and owner policies table-by-table; decide FORCE RLS only after assessing service-role/backend operation.
- Configure production redirect URL plus required local/preview URLs; configure authorized SMTP only if real email flows are required.

**Exit:** signup/sign-in/confirmation/reset/logout/session refresh work with test users; cross-user access denied; all write routes reject unauthenticated/non-admin calls.

### D — Correct monitoring, worker and events (P0/P1)
- Default source to explicit `import`/`unconfigured`, not synthetic. Make source type, stale age, last successful fetch, heartbeat, and error state durable and visible.
- Keep `simulated` isolated and visibly tagged; never publish synthetic values as observed outcomes.
- Implement ingestion adapter only after official authorization and API contract documentation. Add schema validation, rate policy, deduplication/idempotency, bounded retries/backoff, recovery and operational runbook.
- Deploy continuous worker on a persistent host (not Vercel request functions) only after its source/persistence is approved. Add external liveness/readiness checks.
- Use Supabase Realtime only after its DB/replication connections are healthy; authenticate subscriptions and test owner visibility. Disable the current in-process WebSocket for production unless moved to a persistent authenticated service.

**Exit:** restart/reconnect/replay tests pass; one authorized input round appears exactly once; no-data is clearly reported; separate subscriber receives allowed updates; alerts page on stale heartbeat.

### E — Correct fairness, simulation, risk and observability (P1)
- Fairness: commitment equality is a commitment check, not crash outcome verification. Remove seed disclosure from list APIs. Keep result `INSUFFICIENT_DATA` absent official algorithm, evidence, and independent vectors. Record evidence provenance and algorithm version.
- Simulation: explicit dataset/source selection; no silent generated fallback; Decimal arithmetic; store reproducible inputs/config, outcome snapshot and per-bet ledger under authenticated owner.
- Risk: persistent per-user limits and state with atomic DB enforcement, audit trail and restart/concurrency tests. Controls are simulation-only until independently approved official execution integration exists.
- Analytics: owner-scoped indexed queries, pagination/time windows, structured redacted logs, correlation IDs, error monitoring, durable rate limiting or platform-wide controls.

**Exit:** deterministic replay exactly matches ledger; risk limit boundary/concurrency/restart tests pass; fairness vectors pass only when obtained from trusted official source; logs redact credentials and seed material.

### F — Deployment and production acceptance (P0)
- Pin Python/Node versions supported by project; build preview from current branch. Configure frontend public values separately from backend secrets; check only env variable names/targets, never retrieve secret values for audit.
- Deploy preview; run frontend/API/Auth/DB/RLS/worker/Realtime/recovery/security tests before production promotion.
- Run acceptance checklist in `PRODUCTION_TEST_REPORT.md`, capture UTC timestamp, deployment SHA, endpoint statuses and evidence. Verify alerting, restore drill, rollback and real-money disabled.

**Exit:** every applicable acceptance check has executed evidence; external blockers are explicitly accepted by the operator. Do not mark readiness when any P0 is blocked or failed.

## Current blockers and dependencies

- **Vercel:** production project has no project-level environment variables. Backend default SQLite is rejected when `VERCEL=1`; exact live runtime log could not be retrieved. Do not enter secrets until a secure source and target configuration are agreed.
- **Supabase mapping:** current SQLAlchemy model shapes are not compatible with the hosted normalized schema; migrations/catalog need a reviewed table-by-table ownership map.
- **Operator:** no authorized production data-source documentation or credentials; production monitoring remains blocked.
- **Realtime:** health metadata reports DB and replication disconnected; subscription acceptance is blocked.
- **Mail:** Auth SMTP host is unset; email confirmation/reset delivery is unverified.
- **Fairness:** official Aviator server-seed / client-seed / nonce / hash / crash formula and official test vectors are unavailable. Outcome verification is blocked.

## Change control

Each gate should be a small branch-local change set with tests, diff review, and a rollback note. Use additive migrations. Before a hosted mutation, take an available backup/export, inspect exact project identity and current catalog/data, record expected diff, and use a scoped change window. No migration or deployment has been executed by this plan.
