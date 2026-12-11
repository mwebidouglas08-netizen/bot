# Next Production Status

Date: 2026-12-11
Branch: main (pushed)

## Confirmed live state (checked)
- `GET https://bot-phi-blond.vercel.app/api/health` -> ready/ok, `database.connected=true`, `authentication.configured=true`, `monitoring=NO_DATA` (source `import`, no heartbeat), `realtime=not_verified`, worker not running, `REAL_MONEY_ENABLED=false`.
- `GET /api/health/ready` -> 200 ready.
- Data endpoints respond (empty): rounds `[]`, analytics overview zeros, distribution zeros, fairness records `[]`, sessions `[]`, settings 200.

## Implemented in this pass
- Fixed fairness endpoint security gap: `/api/fairness/verify` (+ fairness records/commitment endpoints) now require authenticated Supabase session (`get_current_user`). Unauthenticated verify returns 401.
- Hardened historical import (`POST /api/rounds/import`, admin-only): validates round_id/multiplier/status/source, rejects malformed/completed-without-multiplier records, dedupes within payload and against DB, batch limit 5000, returns `{received,imported,duplicates,rejected,errors}`.
- Tightened round schema validation (`RoundCreate`) with allowed statuses/sources and multiplier bounds.
- Kept fairness honest: verifier returns `INSUFFICIENT_DATA` for crash outcome unless authoritative algorithm/evidence exists; no unrevealed server seeds exposed.
- Small config compatibility fix: accept `SUPABASE_DB_URL`/`POSTGRES_URL` aliases (pushed as `b4b5cee`).

## Tests executed
- `cd backend && python -m pytest -q` -> **19 passed, 1 skipped** (skip: zoneinfo unavailable on local Python 3.8 for one Supabase integration test; guarded).

## Not completed / blocked (cannot be done honestly without external access)
- Live monitoring worker not deployed/running (Vercel is not a persistent worker host). No authorized Aviator data source/credentials provided; I did not invent endpoints.
- No real historical round dataset ingested (no authorized data provided). Import API is ready.
- Supabase Realtime: dashboard has subscription code, but live replication/subscription behavior is **not verified** (needs authenticated session + Supabase realtime enabled/healthy for required tables).
- Two-user RLS isolation not executed (no two test user credentials).
- Frontend production build/E2E browser run not executed in this environment.

## Worker deployment (Railway/Render) - required env vars
Deploy backend as a persistent service (not Vercel) with:
- `DATABASE_URL` (or `SUPABASE_DB_URL`) = Supabase Postgres connection string
- `SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_URL`
- `SUPABASE_ANON_KEY` / `NEXT_PUBLIC_SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY` (server only)
- `SECRET_KEY` (32+ chars)
- `APP_ENV=production`
- `CORS_ORIGINS=https://bot-phi-blond.vercel.app`
- `MONITOR_SOURCE=import` (or `authorized_api` only when an authorized source exists)
- `AUTHORIZED_OPERATOR_API_BASE_URL` / `AUTHORIZED_OPERATOR_API_KEY` only for authorized live source
- `REAL_MONEY_ENABLED=false` (must remain false)

Start command (worker/web): `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (persistent). Monitoring loop runs only on persistent non-Vercel runtime.

## Steps to activate live monitoring (when authorized)
1. Obtain documented/authorized Aviator data-source access + credentials (do not use undocumented endpoints).
2. Deploy persistent backend worker (Railway/Render) with env vars above.
3. Set `MONITOR_SOURCE=authorized_api` and authorized source vars; implement/enable the authorized adapter (currently blocked by missing spec).
4. Confirm `/api/health/monitor` heartbeat updates and rounds ingest with no duplicates.
5. Verify Supabase Realtime publication + dashboard subscription receives new rounds.

## Safety
- Real-money execution remains disabled (`REAL_MONEY_ENABLED=false`).
- No mock live data, no fabricated operator endpoints, no weakened RLS/auth.
