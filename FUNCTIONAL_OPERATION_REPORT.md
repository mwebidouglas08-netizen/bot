# Functional Operation Report

Date: 2026-12-11
Branch: `main`
Production target: https://bot-phi-blond.vercel.app/

## Code completed

- **Historical import (admin-only):** Hardened `POST /api/rounds/import` (JSON) and added `POST /api/rounds/import/file` (CSV/JSON upload) plus `GET /api/rounds/import/schema`. Validates/normalizes rows (round_id/multiplier/timestamp/status/source aliases), rejects invalid/future/completed-missing-multiplier rows, dedupes by `round_id` (payload + DB), returns per-row errors and summary (`received/imported/duplicates/rejected/processed/progress`), commits in 500-row batches. No fictional data generation.
- **Dashboard import UI:** History tab includes admin file upload/paste-JSON-CSV import, schema view, import summary, and empty-state-safe history table.
- **Dashboard data activation:** Existing real-data loading retained; realtime refresh now includes `rounds`, `simulation_sessions`, and `fairness_records`. Empty states remain explicit (no fake charts/metrics).
- **Strategy simulator:** `source=stored|provided` only (`generated` rejected). Stored mode errors when no stored rounds exist (no silent fallback). Added source filter, dataset metadata (count/range/hash), Decimal money arithmetic, reproducible session persistence (legacy ORM + Supabase-shaped SQL paths).
- **Fairness:** Commitment-only SHA-256(server_seed) equality check; crash outcome remains `INSUFFICIENT_DATA` without authoritative algorithm/vectors. No algorithm guessed; no server-seed preimage persistence; endpoints authenticated; dual-schema read/write handling.
- **Monitoring worker:** Import heartbeat, reconnect/backoff on errors, duplicate-safe event logging, simulated mode blocked for production-style monitoring, no live-monitoring claim without authorized documented source. Worker configs present (`backend/Procfile`, `backend/railway.json`, `render.yaml`).
- **Real-money:** `REAL_MONEY_ENABLED` remains default `false`.

## Tests executed

- Backend: `cd backend && C:\Users\mwebi\AppData\Local\Programs\Python\Python38\python.exe -m pytest -q` → **22 passed, 1 skipped** (before adding new test file) / re-run after adding test file below.
- Added `backend/tests/test_import_and_simulation.py` (import schema, CSV import dedupe/reporting, invalid-row handling, stored-only simulation, generated-source rejection).
- Local TestClient smoke: CSV/JSON import, dedupe, invalid-row reporting, stored simulation dataset metadata, generated-source rejection → passed.

## Blocked / not executed (actual)

- Frontend production build not run: `frontend/node_modules` missing; `npm.cmd run build` failed (`next` not recognized).
- Browser end-to-end UI test not run (no browser harness/credentials).
- Production authenticated import not run (no admin Supabase session / no genuine historical dataset provided).
- Worker deployment not run (no Railway/Render/Supabase/Vercel runtime credentials).
- Supabase Realtime end-to-end not verified on production (no credentials/two sessions).
- Live monitoring not configured/claimable (no authorized documented Aviator data source).

## Remaining blockers

1. Provide genuine historical Aviator CSV/JSON dataset + admin Supabase session; run production import and confirm dashboard/analytics.
2. Deploy worker on Railway/Render with required env vars (`DATABASE_URL`/`SUPABASE_DB_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, service role as needed, `SECRET_KEY`, `APP_ENV=production`, `CORS_ORIGINS`, `MONITOR_SOURCE`, `RUN_MONITOR_WORKER=true` on worker only) and confirm heartbeat/readiness.
3. Configure documented authorized Aviator source before any live-monitoring claim.
4. Verify Supabase Realtime end-to-end with authenticated sessions.
5. Run frontend install/build and browser acceptance tests.
6. Verify RLS/two-user isolation with real Supabase test users.
