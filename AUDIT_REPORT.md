# Audit Report

**Date:** 2026-12-11 · Repository plus connected `BOT` Supabase project.

## Existing code audited
- The repository is the pre-existing FastAPI/SQLAlchemy + Next.js dashboard project, not a new app. Existing monitor/fairness/strategy/risk code and original compiled Aviator bundle evidence are retained.
- Backend uses legacy ORM models and default local SQLite configuration, plus admin username/password JWT auth. `create_all()` at startup is not a migration system.
- Frontend uses FastAPI endpoints/WebSocket and previously stored its legacy API token in localStorage. Supabase SSR/browser clients and Auth paths are now present, but dashboard/API cutover remains incomplete.
- Existing monitor supports simulated/import modes. No authorized operator integration or real-money API was found. Fairness evidence does not prove the complete hash input/calculation.
- Development Docker Compose uses static local database credentials and is not a production deployment.

## BOT Supabase project before schema setup
- Ref `lxczixbtysnqklocrqjk`, status `ACTIVE_HEALTHY`, region `eu-west-1`, Postgres 17.12.
- Before migrations, `public` had no application tables and migration history was empty. Storage had standard Supabase-managed tables but no buckets. Existing extensions included pgcrypto in `extensions`.
- Auth enabled email and signup, localhost site URL, empty redirect allowlist. Realtime health reported service active but DB/replication not connected.

## Changes made to hosted BOT project
- Applied seven source-controlled schema/policy/grants/index/trigger/auth-default migrations through Supabase migration tooling. Confirmed ten requested public tables and RLS enabled on all ten.
- Confirmed explicit owner and trusted-server policies. Table privilege audit found default broad Supabase grants and they were revoked in a follow-up migration; anon has no table privileges and no client can truncate/reference app tables. Catalog query confirmed only column-level username update is available for profiles; role update and client historical round insertion are not granted.
- Added `rounds` and owner-scoped `simulation_sessions` to Realtime publication.
- Deployed `health` and authenticated `verify-fairness` Edge Functions; both report ACTIVE. The function HTTP routes have not been invoked through this connector.

## Important remaining findings
1. Existing FastAPI ORM/API still targets separate old persistence and legacy auth for much of the dashboard. Supabase tables are set up, but not yet the app's sole live data path.
2. Realtime reports `db_connected=false`, replication disconnected; actual push/subscription test pending.
3. Auth site URL/redirect allowlist remain localhost until Vercel domain is available.
4. Vercel connector is disconnected and no production deployment URL was provided. Persistent monitoring cannot run on Vercel; needs an approved Railway/Render service and authorized source.
5. Fairness remains conservative and cannot mark the Aviator crash outcome verified without authoritative algorithm proof.
6. Edge rate limiting, two-user RLS integration test, backup restore test and worker reconnect tests remain.

Local backend/frontend test results and audits are documented in `TEST_REPORT.md`. No user-created Supabase Auth account, historical round, storage object, or bucket was seeded during setup.
