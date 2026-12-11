# Deployment Guide

## Current deployment status
The BOT Supabase project (`lxczixbtysnqklocrqjk`) is active. Six version-controlled migrations were applied and the ten app tables/RLS/catalog privileges were verified. `health` and `verify-fairness` Edge Functions report ACTIVE. However, the Vercel connector is disconnected, so no frontend deployment/domain is available; no persistent worker or authorized game data source is deployed. Realtime service reports DB/replication disconnected. End-to-end production is therefore **not ready**.

## Supabase BOT
- Existing project only; no replacement was created. Initial public schema was empty; storage buckets were empty. Migrations are tracked in Supabase history and mirrored in `supabase/migrations/`.
- Verify new migration history before applying any future SQL. Do not rerun/rebase applied migrations. Use additive versioned migrations only.
- Supabase Auth currently has localhost site URL and empty redirect allowlist. After Vercel assigns domains, set exact production and Preview origins, retaining email confirmation and reviewing recovery flow.
- Verify Realtime replication health before depending on live subscriptions.
- Never place the service role key in GitHub Actions or frontend variables; only the publishable key may be `NEXT_PUBLIC_*`.

## Vercel frontend
- Framework: Next.js 16 (React 19); set the Vercel Node runtime to Node.js 22.
- Root directory: `frontend`.
- Install: `npm ci`.
- Build: `npm run build`.
- Configure `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, and `NEXT_PUBLIC_WS_URL` separately for Preview and Production. Set server-only `BACKEND_API_URL` to the persistent FastAPI origin; Next.js rewrites same-origin `/api/*` requests to it. Do not set a browser `localhost` URL in production.
- Only publishable/anon Supabase key belongs in `NEXT_PUBLIC_*`. Do not set a Supabase secret/service key or database URL in the frontend project.
- Configure custom domains and Supabase Auth redirect URLs before enabling login.

## Persistent FastAPI API / worker host
- Deploy backend Docker context from `backend/` on Railway or Render as a persistent service.
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
- Health: `GET /api/health`; worker monitor state: `GET /api/health/monitor`.
- Configure server secrets: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL` (only if used), `DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS`. Secrets belong in host secret settings.
- The existing monitor loop remains in the FastAPI process, and the new Supabase worker store is a helper, not yet a separately deployed worker. Separate worker process/liveness has not been verified. Keep `MONITOR_SOURCE=import` absent an authorized source.

## GitHub Actions
`.github/workflows/ci.yml` runs Python tests, dependency audits, PostgreSQL migration grammar/static checks, frontend lint/typecheck/build and backend Docker build. It does not deploy. Hosted RLS catalog/grant checks were performed; two-user policy integration and edge invocation tests are still outstanding.

## Backup and recovery
Configure Supabase plan-appropriate automated backups/PITR now, before production data is ingested. Export schema and migration history before subsequent changes and test restoration in an isolated project. Store no backups in Git. Record backup timestamp, restore point and verification results in the operator runbook.

## Release gate
Do not call the platform production-ready until project schema/policies, Auth, Realtime, backend ownership migration, data source, worker, backup restore, and deployed frontend/backend health have all been independently verified. Real-money transactions remain disabled and require separate written authorization and settlement/idempotency test acceptance.
