# Production Test Report

**Date:** 2026-12-11 UTC
**Status:** Incomplete — production acceptance failed at frontend and API availability gates.
**Production URL:** `https://bot-phi-blond.vercel.app`
**Supabase project:** BOT `lxczixbtysnqklocrqjk` (`eu-west-1`)

## Executed evidence

| Test | Result | Evidence |
|---|---|---|
| Vercel project lookup | PASS (metadata only) | `bot`, services framework, linked to repository, backend FastAPI + frontend Next.js; project ID `prj_2qgvcRisibGEXf8nOPoZRxzcwrj8`. |
| Production deployment metadata | PASS (build/deployment only) | Deployment `dpl_Bd66iSkd6UPQfEWpzRS89AKG9xX7`, `READY`/`PROMOTED`, production target; built merged commit `6d92cc1c5dfb58b52aae1d380722f87d6915ac61`. |
| Vercel project environment inventory | FAIL / BLOCKED | `list_env_vars` returned `envs: []`. No values retrieved. |
| Frontend HTTP probe | FAIL | `fetch_page` at production root returned `HTTP 500`; response included dashboard shell with blank API/environment/monitor/round fields. |
| API health probe | FAIL / INCONCLUSIVE | `fetch_page` to `/api/health` failed at page-fetch tool layer. No status/body. |
| Supabase health metadata | PARTIAL | Project metadata `ACTIVE_HEALTHY`; service status lists DB/Auth/REST healthy, but Realtime says `db_connected=false`, `replication_connected=false`. Not an app-level health probe. |
| Supabase application row counts | PASS (read-only inspection) | Ten public app tables queried; each count was zero at inspection time. No production writes. |
| Supabase RLS catalog | PARTIAL | RLS enabled on all ten app tables; no FORCE RLS. Policy catalog inspected, behavior not exercised. |
| Auth config readback | PASS (configuration only) | Site URL reads production alias, redirect list includes production and localhost; SMTP host unset, signup enabled, email enabled. No signup or confirmation sent. |
| Local backend tests (current checkout) | PASS | `PYTHONPATH=. .venv/bin/python -m pytest -q` from `backend/`: 21 passed, 1 Starlette TestClient deprecation warning. SQLite/legacy models; not hosted schema evidence. |
| Local frontend checks (current checkout) | PASS | `npm run lint && npx tsc --noEmit && npm run build` from `frontend/` completed successfully. Does not test deployed API integration. |
| Production fairness | NOT RUN | No official formula/test vectors; no production request or seed material submitted. |
| Realtime delivery | NOT RUN | Publication membership found; no subscription test and service reports disconnected DB/replication. |
| Worker ingestion/recovery | NOT RUN | No authorized source; no worker host or restart test. |
| Simulation/risk persistence | NOT RUN | No database/API operation executed; hosted integration not mapped. |
| Security/RLS two-user tests | NOT RUN | No production test users or mutation attempts. |
| Backup/restore | NOT RUN | No production backup/export or restore drill. |

## Root cause assessment for 500

The Vercel project has no project-level environment variables. `backend/app/config.py` defaults `DATABASE_URL` to `sqlite:///./data/aviator.db`; its settings validator raises when `VERCEL=1` and URL is SQLite. `backend/app/database.py` creates the engine at module import. Therefore the deployment is expected to fail during backend function initialization with a configuration exception, a strong source-based explanation for API unavailability. This **does not establish the root document's HTTP 500 cause**: the frontend root is a client-rendered dashboard whose API loads asynchronously, and Vercel invocation/runtime logs were not exposed/retrieved. Root frontend failure and exact runtime stack trace remain unverified.

Even if `DATABASE_URL` were added, the local SQLAlchemy models do not match the hosted BOT schema; pointing the current app at Supabase is not a safe fix. No production application-row writes, database schema changes, Vercel environment changes, or deployments were made during this audit segment. Supabase Auth redirect settings were updated in an earlier audit action and now read back with the production site URL; this is configuration evidence only.

## Acceptance checklist — remaining

- [ ] Production frontend HTTP 200 and all client bundles load.
- [ ] Backend `/api/health` verifies a live database query and returns correct readiness/degraded status.
- [ ] Every API route exercised with expected success and authorization failure.
- [ ] Supabase Auth signup/signin/confirmation/recovery/logout/session refresh verified.
- [ ] RLS and grants tested with anonymous + at least two users + backend role.
- [ ] Persistent write/read/restart/recovery verified with controlled test data and cleanup.
- [ ] Worker authorized-source ingest, dedupe, stale-source alert and recovery verified.
- [ ] Realtime authenticated update delivery and reconnect verified.
- [ ] Fairness verified with official independent vectors; otherwise correctly returns insufficient data.
- [ ] Simulation deterministic replay and historical dataset provenance verified.
- [ ] Persistent risk enforcement across restart/concurrency verified; real money remains disabled.
- [ ] Centralized monitoring/alerts, secret redaction and rate limits verified.
- [ ] Backup and isolated restore completed; rollback procedure confirmed.
- [ ] Dependency, secret-history, auth, RLS, CSRF/CORS, security-header tests complete.
- [ ] Report includes deployment SHA and UTC timestamps for each test.

**Acceptance decision:** **FAIL / NOT READY.** Frontend/API availability is not proven and the frontend returned HTTP 500. No production application-row writes, database schema changes, Vercel environment changes, or deployments were made during this audit segment. Supabase Auth redirect settings were updated in an earlier audit action and now read back with the production site URL; this is configuration evidence only. Do not represent production as ready.
