# Repository Audit Report

**Audit performed:** 2026-12-11 · **Scope:** checked out repository and connected Supabase metadata available to this session.

## Findings
- Application is an existing FastAPI + SQLAlchemy backend and Next.js 14 dashboard; it is not a new scaffold. Existing framework code, risk/simulation/fairness services and bundle evidence were retained.
- Existing backend is primarily SQLite-compatible ORM with global integer-keyed tables; its deployment docs describe PostgreSQL but there is no Supabase schema/client integration in baseline.
- Baseline frontend consumed FastAPI, used an admin login flow with a token in `localStorage`, polled APIs and used a FastAPI WebSocket; it had no Supabase SSR client, callback or Realtime subscriptions. The current repository adds the Supabase path and has upgraded Next.js to 16.5.1, React to 19.3.1 and Recharts to 3.11.3, but the older dashboard/API auth contract remains for compatibility.
- Existing FastAPI process creates tables on startup with SQLAlchemy `create_all`; this is not a reproducible production migration history and is unsafe for direct use with the newly proposed Supabase schema.
- Existing monitor supports simulated/import modes. No authorized operator source or protocol contract is supplied; there is no basis for a real-time operator connection or real-money execution.
- Existing fairness service is deliberately conservative. Bundle/source evidence contains fairness field names but not a proven complete hash preimage or exact crash algorithm. Matching the supplied sample alone is not independent proof.
- Existing rounds API includes an admin-only delete route. Before production cutover, confirm it cannot be exposed to untrusted principals and retire destructive historical mutations.
- Existing compatibility admin credentials/default secret are development defaults. Production must replace or disable legacy bootstrap auth and rotate all credentials.
- Docker Compose uses local Postgres with hard-coded development credentials. It is local-only and not a production managed-database setup.
- No `.env.example` or `.gitignore` was present in this checkout at initial inspection; both are now added. Local SQLite artifacts are ignored, not removed from the workspace.

## Supabase discovery
The connected project matching the repository account is ref `afuzgdrllxrrtaxlzcvw`, in `eu-west-1`, and was reported **INACTIVE**. Auth configuration and key metadata were readable. Health reported no active services; migration list timed out. Table/schema/policy/storage/function metadata could therefore not be reliably inspected. No migration was applied and no production data was changed.

## Bundle verification
Repository notes identify the original local bundle evidence and report `webpackChunkng_aviator`, `v4.2.116-hotfix-3`, Angular/RxJS, SmartFox/SFS2X, ExtensionRequest, BetHandler/CashOutHandler/CancelBetHandler, fairness/seed fields and Bet/Run/End states. These are evidence of frontend behavior, not authorization for automated wagering and not sufficient to prove server-side fairness implementation details.

## Remediation now present
Added Supabase SQL schema and RLS migrations, Supabase Auth SSR/browser files and login/callback flow, server-side PostgREST helper, worker data validation/idempotent upsert helpers, authenticated conservative fairness Edge Function, health function, static migration checks, backend unit tests and CI. More detail: `SUPABASE_INTEGRATION_PLAN.md` and `SUPABASE_SECURITY_POLICIES.md`.

## Critical remaining blockers
1. Reactivate/confirm the identified Supabase project and obtain schema/migration inspection; review the additive migration diff and apply after backup.
2. Run RLS integration tests against local and hosted Supabase, including cross-user and unauthenticated attempts.
3. Migrate existing backend persistence/auth to Supabase user-owned records; legacy ORM/legacy login still power most API routes.
4. Provide an authorized data source and separately deploy/verify persistent worker; no live monitoring can be claimed.
5. Establish fairness algorithm from independently verifiable authoritative specification/records before a `VERIFIED` crash output is possible.
6. Vercel/Railway/Render environments, actual deployment URLs, and preview/production secrets are not available in this workspace.
