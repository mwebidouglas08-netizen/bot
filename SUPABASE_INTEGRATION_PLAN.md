# Supabase Integration Plan and Current BOT Project Audit

**Status date:** 2026-12-11 · **Project:** `BOT` (`lxczixbtysnqklocrqjk`, `eu-west-1`)

## Existing application
- `backend/`: FastAPI + SQLAlchemy, legacy local SQLite/Postgres ORM, legacy admin login/JWT, round/history import, fairness verifier, strategy simulator/risk manager, monitoring loop and FastAPI WebSocket.
- `frontend/`: Next.js App Router dashboard with overview, monitor, history, fairness, simulator, risk, analytics, logs and settings. The existing dashboard still consumes legacy FastAPI APIs for much of its data and retains its old auth contract.
- Inspected bundle evidence in repository: `webpackChunkng_aviator`, `v4.2.116-hotfix-3`, Angular/RxJS, SmartFox/SFS2X ExtensionRequest, Bet/CashOut/Cancel handlers, fairness fields and Bet/Run/End game states. This establishes no operator authorization or transaction API.

## Connected BOT project inspection (before writes)
- Project is `ACTIVE_HEALTHY`, Postgres 17.12, region `eu-west-1`.
- Public application schema was empty; no public app tables or migration history existed. Existing storage schema tables are Supabase-managed; `storage.buckets` was empty. Existing extensions included `pgcrypto` in `extensions`, so the migration uses that extension idempotently.
- Auth was active with email auth enabled, signups allowed, confirmation required, localhost site URL. The local redirect `http://localhost:3000/**` is now allowlisted; production URLs are not known yet.
- Realtime and REST health reports show active; Realtime health metadata reported `db_connected=false` and `replication_connected=false`, so live Realtime transport still requires verification.
- Applied seven versioned migrations using Supabase's migration API after confirming the public app schema was empty. Migration history now contains `20261211065013`, `20261211065020`, `20261211065027`, `20261211065031`, `20261211065109`, `20261211065308`, and `20261211065447` (see database migration list for tool-generated versions/names).
- Confirmed 10 required public tables exist, RLS is enabled on all 10, 9 explicit policies are present (server-only fairness/monitor/audit writes intentionally have no client read/write policy), publication includes rounds and simulation sessions, and no storage buckets exist.
- Critical privilege audit found Supabase default broad grants after initial RLS migration; added/applied migration `client_grants` to revoke all anon/authenticated default grants and regrant only necessary privileges. Confirmed anon has no table privileges; anon cannot select/insert/truncate rounds; authenticated cannot insert rounds, select fairness records, truncate/reference sensitive tables, or update profile role; authenticated username update is column-limited.
- Deployed Supabase Edge Functions `health` (JWT not required) and `verify-fairness` (JWT required), both report `ACTIVE`. No function invocation test is available through the connected tool, so HTTP behavior is not yet verified.

## Current limitations and bugs
1. Legacy SQLAlchemy models/API remain separate from the normalized Supabase UUID schema. Most dashboard APIs still read/write legacy SQLite/Postgres, not BOT's Supabase tables; production data path cutover is incomplete.
2. Supabase Auth UI/browser/SSR clients exist, but dashboard API authorization/data ownership has not been fully moved off legacy auth/localStorage.
3. Existing monitor runs inside FastAPI process. No separate Railway/Render worker is deployed and no authorized data source is configured.
4. Realtime publication is installed but the health metadata did not confirm replication connection and no real change was observed end-to-end.
5. The actual full Aviator fairness preimage/hash extraction/crash formula remains unproven. Function intentionally does commitment-only checking and never claims a crash result is verified.
6. Risk settings schema and legacy simulation risk checks exist, but the active Supabase risk settings are not yet enforced by a Supabase-backed simulation API. No real-money execution is enabled.
7. Vercel integration is disconnected; no production domain/environment exists. Vercel cannot host the persistent monitor; a separate service is needed.

## Security model in BOT
- RLS on all application tables; least-privilege table grants now supplement policies (RLS alone does not restrict TRUNCATE/REFERENCES). Public historical rounds are authenticated-readable; authoritative writes are service-only.
- Strategies/risk settings are owner-scoped. Simulation rows are owner-readable and service-write-only. Fairness data containing server seeds and monitor/audit records are not client readable.
- `service_role` must remain in Edge/backend/worker secrets. The public publishable key is used in browser only.
- Profile role changes are blocked by trigger and database column grants.

## Remaining rollout plan
1. Connect Vercel and confirm production domain. Configure Auth redirect URL and `ALLOWED_ORIGINS` for the exact production/preview domains.
2. Add Supabase URL and publishable key to Vercel. Deploy Next frontend with root directory `frontend`; verify login, session refresh, Edge health and database requests.
3. Build/cut over FastAPI routes to verified Supabase sessions and user-owned queries; do not ship legacy admin defaults or a SQLite production store.
4. Implement persistent worker deployment on Railway/Render using server-only Supabase credentials, authorized source only, idempotent ingestion, backoff and heartbeat.
5. Exercise RLS using two real test users on a staging project, perform positive/negative writes, validate Realtime with actual updates, and verify backup restore.
6. Keep real-money disabled until documented operator API authorization and independently tested settlement/reconciliation are available.
