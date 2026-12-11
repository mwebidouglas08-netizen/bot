# Development Status

**As of:** 2026-12-11 · **Branch:** `arena/849c16b7-bot` (active)

## Summary

**Production is not ready.** The production frontend returned HTTP 500 and `/api/health` could not be fetched. No source, schema, production rows, Vercel environment values, or deployment were changed in this audit segment. Supabase Auth redirect settings were updated in the preceding audit action and now read back as production URL plus localhost callback. `PRODUCTION_AUDIT.md` and linked artifacts contain findings and remediation gates.

## Vercel / production

- Connected Vercel project `bot` (`prj_2qgvcRisibGEXf8nOPoZRxzcwrj8`), services mode: `backend` FastAPI/Python, `frontend` Next.js. Production alias `bot-phi-blond.vercel.app`.
- Production deployment `dpl_Bd66iSkd6UPQfEWpzRS89AKG9xX7` is `READY`/`PROMOTED` and uses merged commit `6d92cc1c5dfb58b52aae1d380722f87d6915ac61`; this only establishes build/deployment metadata, not service health.
- The Vercel project environment inventory returned zero entries. `backend/app/config.py` defaults to SQLite and rejects that URL when `VERCEL=1`; the SQLAlchemy engine is created at import. This predicts backend/API startup failure, but does not establish the root frontend document's HTTP 500 cause; no invocation stack trace was retrieved.
- The backend's legacy ORM does not match BOT's hosted normalized UUID schema; do not solve the 500 by blindly setting a production `DATABASE_URL`.
- Auth redirect readback now has the production site URL and local callback, after an earlier update/readback discrepancy. SMTP host is still unset; no real auth flow was tested.

## Supabase BOT project

- Target verified: `BOT`, ref `lxczixbtysnqklocrqjk`, region `eu-west-1`, metadata `ACTIVE_HEALTHY`.
- Seven applied migrations inventory and ten app tables are recorded in the production audit. All ten app tables had zero rows when inspected; no production write was made.
- RLS enabled on all ten application tables; FORCE RLS false. Nine policies inspected at catalog level only; no two-user policy behavior tested.
- `rounds` and `simulation_sessions` are in Realtime publication. Service health reported `db_connected=false` and `replication_connected=false`; subscription delivery is not verified.
- Health and fairness Edge Functions are active by metadata. No function invocation test was run.

## Source review findings

- Legacy FastAPI API/auth and SQLAlchemy database remain; frontend has a separate Supabase Auth path.
- Settings and rate-limit counters are process-local. Vercel skips monitor and WebSocket tasks by design.
- `simulated` source generates synthetic rounds; `import` is passive; `authorized_api` has no documented adapter.
- Fairness Edge Function checks SHA-256 commitment equality only and returns `INSUFFICIENT_DATA` for a matching commitment; this is not crash-outcome verification. Legacy candidate algorithm tests are not independent operator vectors.
- Realtime and persistent worker recovery are not established. Real-money flag remains disabled.

## Tests and acceptance

Current-checkout local backend tests passed: 21 passed, 1 deprecation warning, using SQLite and legacy models. Frontend lint, TypeScript check, and production build also passed. These local checks do not establish hosted schema/API compatibility. No production API acceptance suite, authenticated RLS test, worker recovery test, fairness vector suite, backup/restore drill, or end-to-end production acceptance was run. Historical CI from merged PR #2 also does not demonstrate current production readiness. Check `PRODUCTION_TEST_REPORT.md` for precise executed checks.

## Required blockers

1. Capture/reproduce runtime API cause and provide safe persistent DB configuration only after schema mapping.
2. Reconcile backend API persistence with existing BOT schema; use additive migrations and backups.
3. Unify Supabase Auth and API authorization; verify RLS with multiple users.
4. Obtain documented authorized data source and deploy persistent worker; otherwise live monitoring stays blocked.
5. Restore and test Realtime DB/replication connection.
6. Obtain official fairness specification and independent vectors; otherwise outcome verification stays insufficient.
7. Complete simulation/risk persistence, analytics, logging, shared rate limiting, security tests and backup/restore.
8. Pass production deployment and acceptance gates with evidence. Keep real-money execution disabled.
