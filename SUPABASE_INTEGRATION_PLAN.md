# Supabase Integration Plan and Initial Audit

**Status date:** 2026-12-11 · **Working branch:** `arena/849c16b7-bot`

## Existing architecture found
- `backend/`: FastAPI application, SQLAlchemy persistence, Pydantic validation, legacy username/password + signed JWT auth, REST APIs, a local monitor loop, WebSocket status feed, fairness verifier, risk manager and deterministic strategy simulator. SQLite is the default; `DATABASE_URL` can select PostgreSQL.
- `frontend/`: Next.js 14 / React / TypeScript, Tailwind and Recharts dashboard. Existing dashboard calls the FastAPI REST API and its WebSocket, and currently uses a legacy bearer token in browser local storage.
- `docs/`: deployment and user guide existed. Docker Compose runs a standalone PostgreSQL alongside API and frontend.
- The repository contains an inspected compiled Aviator bundle. README and status record actual evidence: `webpackChunkng_aviator`, `v4.2.116-hotfix-3`, Angular/RxJS, SmartFox/SFS2X `ExtensionRequest`, Bet/CashOut/Cancel handlers, fairness UI fields and Bet/Run/End states. No permitted operator API credentials/documentation were found.

## Supabase discovery and safety
- The connected account lists a project named `mwebidouglas08-netizen's Project`, ref `afuzgdrllxrrtaxlzcvw`, region `eu-west-1`, database host `db.afuzgdrllxrrtaxlzcvw.supabase.co`, status **INACTIVE**. Auth config could be read (email enabled, signup allowed, localhost site URL); the key listing includes a publishable key and a masked secret key.
- Health lookup reported no active services and migration listing timed out. The API could not establish current tables, policies, extensions, buckets, Edge Functions, migration history, or live connectivity. No database write, project restore, or credential material was attempted. This avoids changing an existing production database without a schema baseline.
- Project URL is derivable as `https://afuzgdrllxrrtaxlzcvw.supabase.co`; key values are intentionally not stored in this repo. Configure secrets using the platform secret manager.

## Existing bugs / risks and missing behavior
1. Legacy application tables differ from the normalized Supabase schema; current SQLAlchemy models use integer IDs, floats, usernames/password hashes and global strategy/simulation rows. They cannot safely be pointed at the new UUID/RLS schema without a route/data migration.
2. The existing frontend uses localStorage for a legacy API token and is not yet fully migrated to Supabase Auth. New SSR/browser clients, auth callback/login UI, session-refresh middleware, and a backend token-validation dependency/endpoint are added, but the older dashboard/API auth contract remains for compatibility.
3. Existing worker loop is local SQLAlchemy-based and starts inside FastAPI lifespan. A separate durable Railway/Render worker process, deployment credentials, health/restart verification and authorized live source are not present.
4. Bundle evidence does not independently prove exact Aviator fairness seed preimage, concatenation, extraction, or multiplier algorithm. The existing verifier correctly reports insufficient data for unsupported proof.
5. The dashboard's WebSocket is FastAPI-hosted, not Supabase Realtime. Supabase Realtime schema subscription scaffold is provided; it cannot be exercised while project services are inactive.
6. No environment values, deployed Vercel/Railway/Render target, or hosted authorization was supplied; deployments cannot be truthfully claimed.

## Integration implemented in repository
- Additive timestamped SQL migrations define profiles, rounds, fairness, commitments, monitoring events, user strategies, simulation sessions/bets, risk settings and audit logs, checks, constraints, indexes, triggers, RLS and publication membership.
- Browser and SSR Supabase clients use only public URL/publishable key. Python server-side helpers use service-role credentials only from environment, validate Supabase Auth via Auth's user endpoint, and provide normalized worker writes with event/round idempotency.
- Added Auth SSR middleware, sign-in/register/password reset route and auth callback. Added a JWT-verified `verify-fairness` Edge Function which verifies only SHA-256 commitment and returns `INSUFFICIENT_DATA` when crash calculation is not independently established; writes use server-side service key after user authentication.
- Legacy backend remains intact to preserve working functionality. Migration must be staged and tested before making Supabase the sole store/auth provider.

## Database migration plan
1. Restore/activate the identified existing project only after an operator confirms availability and appropriate intent; inspect `information_schema`, `pg_policies`, `pg_publication_tables`, `pg_extension`, `storage.buckets`, Auth configuration and migration history.
2. Back up schema/data before any writes; compare current tables against migrations. Reconcile existing objects additively; do not drop/rename tables or overwrite data.
3. Apply `supabase/migrations/20261211000100_profiles_and_rounds.sql` through `20261211000400_realtime_publication.sql` to a disposable local Supabase/Postgres test first, then to the hosted project via version-controlled migration tooling after reviewed diff.
4. Exercise RLS with anon, authenticated user A/user B, and service-role test contexts. Confirm owner isolation and trusted-only writes.
5. Migrate backend round/auth/simulation API one domain at a time, reconcile existing SQLite/Postgres history, then retire legacy auth only after cutover tests pass.

## Security requirements
- No service key, database URL or app signing key in browser code. Never commit `.env`.
- RLS is enabled for all public application tables. Round history is authenticated-readable and trusted-write-only; user records are owner-scoped; monitoring events have no client policies; private audit has owner read-only policy.
- User profile role mutation is blocked by a trigger for non-service callers. Edge function validates the caller with Supabase Auth before using service key.
- Keep real-money execution disabled. A frontend bundle is not an authorization contract.

## Deployment plan
- Vercel frontend root: `frontend/`, install `npm ci`, build `npm run build`; configure public Supabase URL/key plus backend API/WS URLs per Preview/Production.
- Railway or Render persistent Python service: `backend/` Dockerfile, command `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`; set trusted Supabase and signing/database secrets only in service secrets; source remains `import` until an authorized adapter exists.
- GitHub Actions run backend tests, frontend typecheck/lint/build, migration static checks and Docker build. Add live deployment environments only when credentials and deployment access are available.

## Files changed / planned
Added `supabase/` schema/migrations/functions/config, frontend Supabase SSR/browser clients + auth route/middleware, backend service/auth helpers, environment template, CI workflow, audit/deployment/reporting docs. Existing dashboard, fairness and simulation implementations are retained. Production API/storage cutover remains pending schema discovery and authorization to proceed against the inactive project.
