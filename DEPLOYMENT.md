# Deployment Guide

## Current deployment status
The BOT Supabase project (`lxczixbtysnqklocrqjk`) is active. Seven version-controlled migrations were applied and the ten app tables/RLS/catalog privileges were verified. `health` and `verify-fairness` Edge Functions report ACTIVE. However, the Vercel connector is disconnected, so no frontend deployment/domain is available; no persistent worker or authorized game data source is deployed. Realtime service reports DB/replication disconnected. End-to-end production is therefore **not ready**.

## Supabase BOT
- Existing project only; no replacement was created. Initial public schema was empty; storage buckets were empty. Migrations are tracked in Supabase history and mirrored in `supabase/migrations/`.
- Verify new migration history before applying any future SQL. Do not rerun/rebase applied migrations. Use additive versioned migrations only.
- Supabase Auth currently has localhost site URL and empty redirect allowlist. After Vercel assigns domains, set exact production and Preview origins, retaining email confirmation and reviewing recovery flow.
- Verify Realtime replication health before depending on live subscriptions.
- Never place the service role key in GitHub Actions or frontend variables; only the publishable key may be `NEXT_PUBLIC_*`.

## Vercel multi-service project (configured; hosted deployment not verified)
- Root `vercel.json` defines `backend` (`backend/`, FastAPI) and `frontend` (`frontend/`, Next.js) services.
- Root rewrites route `/api/*` directly to the backend and all other paths to the frontend. Browser API calls remain same-origin; no service binding is needed or configured.
- Configure backend `DATABASE_URL` to durable external PostgreSQL. The app rejects SQLite when `VERCEL=1` and skips local schema/default-admin bootstrapping; provision schema and credentials out of band. Set Supabase/application secrets only on the backend service. The frontend needs `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`; never expose a service-role key or DB URL in frontend variables.
- The Vercel runtime skips the in-process monitor and WebSocket publisher. The monitor/worker needs a separate persistent host and durable storage; no dedicated worker command/service has been implemented. Keep the frontend WebSocket URL unset unless a separately deployed socket endpoint is available.
- Configure custom domains and Supabase Auth redirect URLs before enabling login. Vercel service routing/deployment have not been exercised; the Vercel connector remains disconnected.

## Persistent FastAPI worker host
- A persistent host is still required for monitor jobs and live WebSocket publishing; this worker is not yet separately packaged/deployed. The existing FastAPI Docker image can serve HTTP on such a host, but a dedicated worker process/command remains to be implemented.
- Health: `GET /api/health`; worker monitor state: `GET /api/health/monitor`.
- Configure server secrets: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL` (only if used), `DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS`. Secrets belong in host secret settings.
- Keep `MONITOR_SOURCE=import` absent an authorized source.

## GitHub Actions
`.github/workflows/ci.yml` runs Python tests, dependency audits, PostgreSQL migration grammar/static checks, frontend lint/typecheck/build and backend Docker build. It does not deploy. Hosted RLS catalog/grant checks were performed; two-user policy integration and edge invocation tests are still outstanding.

## Backup and recovery
Configure Supabase plan-appropriate automated backups/PITR now, before production data is ingested. Export schema and migration history before subsequent changes and test restoration in an isolated project. Store no backups in Git. Record backup timestamp, restore point and verification results in the operator runbook.

## Release gate
Do not call the platform production-ready until project schema/policies, Auth, Realtime, backend ownership migration, data source, worker, backup restore, and deployed frontend/backend health have all been independently verified. Real-money transactions remain disabled and require separate written authorization and settlement/idempotency test acceptance.
