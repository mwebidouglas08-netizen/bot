# Deployment Guide

## Current deployment status
No deployment was performed. The connected Supabase project (`afuzgdrllxrrtaxlzcvw`) is reported INACTIVE and the migration listing timed out. There is no supplied Vercel/Railway/Render project or authorized live source. The repository configuration below is preparation, not a claim that a hosted environment is operational.

## Supabase (existing project only)
1. Confirm/activate the project from the Supabase dashboard. Do not create a replacement project.
2. Back up existing schema/data and inspect current tables, policies, extensions and migration history.
3. Test all SQL under `supabase/migrations/` against a disposable Supabase/Postgres 17 instance. Review diff against the actual project before applying; migrations are additive and must not be run blind against production.
4. Apply through Supabase CLI migration history after schema review (e.g. `supabase link --project-ref <ref>` then `supabase db push`). Never put the service key into GitHub Actions or Vercel frontend variables.
5. Set Supabase Auth site URL and redirect allowlist to the real app origins for preview and production; review email confirmation and password reset behavior.

## Vercel frontend
- Framework: Next.js 16 (React 19); set the Vercel Node runtime to Node.js 22.
- Root directory: `frontend`.
- Install: `npm ci`.
- Build: `npm run build`.
- Configure `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_API_BASE_URL`, and `NEXT_PUBLIC_WS_URL` separately for Preview and Production.
- Only publishable/anon Supabase key belongs in `NEXT_PUBLIC_*`. Do not set a Supabase secret/service key or database URL in the frontend project.
- Configure custom domains and Supabase Auth redirect URLs before enabling login.

## Persistent FastAPI API / worker host
- Deploy backend Docker context from `backend/` on Railway or Render as a persistent service.
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
- Health: `GET /api/health`; worker monitor state: `GET /api/health/monitor`.
- Configure server secrets: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_DB_URL` (only if used), `DATABASE_URL`, `SECRET_KEY`, `CORS_ORIGINS`. Secrets belong in host secret settings.
- The existing monitor loop remains in the FastAPI process, and the new Supabase worker store is a helper, not yet a separately deployed worker. Separate worker process/liveness has not been verified. Keep `MONITOR_SOURCE=import` absent an authorized source.

## GitHub Actions
`.github/workflows/ci.yml` runs Python tests, static migration checks, frontend lint/typecheck/build and backend Docker build. It does not deploy. Hosted schema integration/RLS testing is intentionally separate and is currently blocked by inactive project status.

## Backup and recovery
Before production migration, configure Supabase plan-appropriate automated backups/PITR and test restoration in an isolated project. Export schema and migration history before changes. Store no backups in Git. Record backup timestamp, restore point and verification results in the operator runbook.

## Release gate
Do not call the platform production-ready until project schema/policies, Auth, Realtime, backend ownership migration, data source, worker, backup restore, and deployed frontend/backend health have all been independently verified. Real-money transactions remain disabled and require separate written authorization and settlement/idempotency test acceptance.
