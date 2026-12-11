# Test Report

**Run date:** 2026-12-11. Report separates local tests from hosted metadata verification.

## Local checks passed
- Backend `python -m pytest -q`: **21 passed**, including Vercel serverless SQLite/runtime guard tests, with one Starlette deprecation warning about using `httpx` with `starlette.testclient`.
- Frontend `npm run lint`: passed.
- Frontend `npx tsc --noEmit`: passed.
- Frontend `npm run build`: passed (Next.js 16.5.1, React 19.3.1, Recharts 3.11.3).
- Frontend `npm audit --audit-level=high`: 0 vulnerabilities.
- Backend `pip-audit -r requirements.txt`: no known vulnerabilities found.
- `scripts/validate_migrations.py`: PostgreSQL grammar parse and static checks passed for the seven migration files.
- Vercel multi-service configuration parses as valid JSON; this does not verify service provisioning or hosted routing.
- GitHub Actions PR run #1 passed all backend, frontend and Docker jobs (including migration checks, dependency audits and Next.js production build). GitHub noted that several action runtimes are being forced from Node 20 to Node 24; this was a warning, not a failed job.

## Hosted BOT project verified
- Project `lxczixbtysnqklocrqjk` reports `ACTIVE_HEALTHY`; DB, Auth and REST services reported healthy.
- Applied seven migrations using Supabase migration service; `list_migrations` contains the versioned migration history.
- Catalog query found exactly the ten application tables in `public`; all ten have RLS enabled.
- Catalog query found nine explicit client-facing policies; sensitive fairness, monitoring and audit tables are server-only.
- Privilege audit after the grants migration: anon has no app table privileges; anon round read/insert/truncate denied; authenticated round insert denied; fairness records unreadable to authenticated; truncate and REFERENCES denied; profile `username` update allowed while `role` update is denied.
- Realtime publication lists `rounds` and `simulation_sessions`.
- No storage buckets existed before or after setup.
- `health` (verify_jwt=false) and `verify-fairness` (verify_jwt=true) Edge Functions report `ACTIVE`.

## Not fully verified / blocked
- Cross-user record access with two real Auth users and attempted RLS writes: not run. The database catalog/grant/policy configuration was checked, but actual user-session HTTP requests were unavailable through the connector.
- Supabase Edge Function HTTP invocations: not run; connector supports function deployment/listing but no invoke action.
- Realtime: migration publication is present, but project health metadata says `db_connected=false` and `replication_connected=false`; no actual change event was observed.
- Auth email confirmation/password reset with a test account: not exercised. Project currently points to localhost and allows the local `http://localhost:3000/**` callback; production/preview URLs remain unset.
- Applying migrations on a fresh local Supabase/Postgres instance and local Docker startup: not run. GitHub Actions built the backend Docker image successfully. SQL grammar parsing is not database execution.
- Vercel/backend/worker deployment and production URLs: not run. Vercel connector is disconnected; no authorized operator data source or worker host was connected.
- Backup/restore, prolonged worker operation, restart/reconnect and concurrency tests: not run.

No claim of end-to-end production operation is made from these checks.
