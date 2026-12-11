# Test Report

**Run date:** 2026-12-11 · Commands and outcomes recorded from this workspace only.

## Passed
- `cd backend && .venv/bin/python -m pytest -q` — **18 passed**, 1 Starlette warning that using httpx with `starlette.testclient` is deprecated; the test suite still passes.
- `cd frontend && npm run lint` — passed, no ESLint warnings/errors.
- `cd frontend && npx tsc --noEmit` — passed.
- `cd frontend && npm run build` — passed; Next.js 16.5.1 generated `/`, `/login`, and `/auth/callback` routes.
- `cd frontend && npm audit --audit-level=high` — passed, 0 reported vulnerabilities.
- `cd backend && pip-audit -r requirements.txt` — passed, no known vulnerabilities found.
- `backend/.venv/bin/python scripts/validate_migrations.py` — PostgreSQL parser accepted all four migration files; static filename/order, no destructive `DROP TABLE`, and RLS-enabled-table coverage also passed.

## Not run / blocked
- Applying migrations to a clean PostgreSQL/Supabase database: not run (no local database service/CLI available). PostgreSQL grammar parsing passed, but parser checks do not validate permissions, extension availability, trigger execution, or migration behavior.
- Hosted migration, schema inspection and RLS tests: not run; existing connected project is reported INACTIVE and migration listing timed out.
- Auth integration with active project, password/email flow: build only; no active Supabase endpoint to verify.
- Realtime live event and reconnect test: not run; project services inactive.
- Worker prolonged operation, restart, network interruption, authorized source integration: not run; no authorized source or deployed worker.
- Docker build/startup and API connectivity: not run; `docker` executable is not installed.
- Vercel/Railway/Render deployment and production URL checks: not run; no deployment environment provided.
- SAST/runtime security scanning: not run. Dependency audits passed after upgrading vulnerable pinned backend/frontend libraries.

Static migration checks are not a substitute for database execution. No hosted project changes are claimed.
