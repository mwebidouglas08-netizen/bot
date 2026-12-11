# Development Status

**As of:** 2026-12-11 · **Branch:** `arena/849c16b7-bot` (active)

## Supabase BOT project
- Connected project `BOT`, ref `lxczixbtysnqklocrqjk`, `eu-west-1`, reports `ACTIVE_HEALTHY`; PostgreSQL/Auth/REST are healthy.
- Before changes, the public app schema was empty and no migration history existed. Storage had no buckets. Applied seven ordered migrations and confirmed all 10 required app tables exist with RLS enabled.
- Verified table grants after discovering default grants: anon has no application-table privileges; anon cannot read/write rounds or truncate; authenticated cannot insert rounds, read fairness seeds, truncate/reference application tables, or change profile role; profile username update is column scoped.
- Supabase Auth is running. Current config uses localhost as site URL and no redirect allowlist; production URL must be set after Vercel is connected.
- Deployed Edge Functions `health` and `verify-fairness`, both report ACTIVE. Edge HTTP invocation not yet tested.
- Realtime publication contains rounds and simulation sessions. Health metadata reports the Realtime service as active but `db_connected=false` and `replication_connected=false`; end-to-end Realtime remains unverified.

## Code delivered
- Timestamped, source-controlled Supabase migrations for profiles, rounds, fairness, commitments, monitoring events, strategies, simulations, risk, audit, RLS/policies, least-privilege grants, Realtime publication, updated-at triggers.
- Next.js Supabase SSR/browser clients, auth routes/callback/session refresh, dashboard Realtime subscriptions; existing legacy API integration remains for compatibility.
- Python server-only Supabase/Auth client, worker input validation/idempotent writes, Supabase auth dependency.
- Edge `health` and conservative SHA-256 commitment verifier. It does not assert Aviator outcome verification without authoritative algorithm proof.
- CI, dependency auditing, docs, security plan and production readiness checklist.

## Local tests run
- Backend: **18 passed**, 1 Starlette TestClient deprecation warning.
- Frontend ESLint, TypeScript check and optimized Next.js production build: passed.
- npm audit and pip-audit: no known vulnerabilities reported.
- PostgreSQL parser/static migration checks: passed.
- GitHub Actions Docker image build passed; local Docker runtime startup was not exercised.

## Production blockers
1. Vercel connector is disconnected; no frontend deployment or URL. Need Vercel connected and production domain to configure Auth allowlist/CORS and verify deployed site.
2. Full backend/user data cutover is incomplete: existing dashboard API still uses legacy auth/localStorage and legacy database for several areas; the Supabase schema is not yet the sole application data path.
3. No persistent worker deployment or authorized live data source. Historical import/simulation can be developed, but live monitoring is not connected.
4. Realtime engine DB/replication connectivity is not confirmed.
5. Edge functions are deployed but not invoked through this connector; endpoint validation not performed.
6. Auth email flow has not been tested with a real user; SMTP/domain setup and production redirect URLs remain.
7. Full RLS cross-user tests with two authenticated users and backup/restore exercise remain.
8. Fairness crash algorithm remains insufficiently established; full round fairness output cannot be marked verified.

Real-money execution stays disabled. Commit/push/PR status is reported in the final response.
