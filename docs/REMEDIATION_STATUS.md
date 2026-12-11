# Aviator Analysis Platform — remediation status

**Status: in progress; not production-ready or production-verified.** This report records only inspection and checks actually performed on branch `arena/849c16b7-bot`. No deployment, migration, commit, push, or production-browser test was performed.

## 1. Repository and deployment state

- Working tree is on `arena/849c16b7-bot`, based on `19cfa7feb94cc0ad6d4516a8474c8d15df36007f`.
- The Vercel connector previously identified the existing project `bot` (`prj_2qgvcRisibGEXf8nOPoZRxzcwrj8`), latest promoted deployment from commit `dcad91654520ad032d0a57a60903f4c0a2176324`.
- A fresh Vercel environment-variable listing returned **no variables**. The latest deployment's READY/PROMOTED label is not runtime acceptance evidence.
- No code was deployed from this branch. No production URL was tested in a browser.

## 2. Feature map and current state

| Area | Main source / API | Current status and remaining evidence |
|---|---|---|
| Health and readiness | `backend/app/api/routes/health.py`; `/api/health`, `/api/health/ready`, `/api/health/monitor` | Liveness/readiness and dependency status implemented. Readiness requires DB and, in production, Supabase auth configuration. Live DB/auth/worker status is unverified. |
| Database runtime | `backend/app/config.py`, `backend/app/database.py` | SQLite is local-only; Vercel reports missing/ephemeral DB as unready instead of silently using local disk. Durable production connection is not configured or tested. |
| Authentication | `backend/app/security/auth.py`, `backend/app/api/routes/auth.py`; `/api/auth/*` | Supabase bearer tokens are validated against Supabase Auth; profile role is read using caller JWT and fails closed. Legacy username/password login is disabled when Supabase is configured and blocked in production without it. Live token validation, role tests against real users, and ownership checks remain unverified. |
| Frontend session | `frontend/src/proxy.ts`, `frontend/src/app/login/page.tsx`, `frontend/src/app/auth/callback/route.ts` | Supabase login, registration, recovery UI and SSR session gate implemented. Callback/recovery behavior has not been exercised in a live Supabase project. |
| API client | `frontend/src/lib/api.ts` | Supabase session bearer, timeout/cancellation, safe GET retry, structured errors, response shape checks and paged history helper implemented; no browser integration tests. |
| Round history | `backend/app/api/routes/rounds.py`, `frontend/src/components/Dashboard.tsx` | Search/source/multiplier/time/sort/page filters, count header, CSV for current page and empty/loading states added. Unit tests cover search/count. Production-schema persistence compatibility is not established. |
| Monitoring | `backend/app/services/game_monitor.py`, health route | Default source is passive import; simulated status is explicitly degraded; no undocumented operator endpoint is invented. No authorized source adapter or persistent external worker was tested. |
| Fairness | `backend/app/services/fairness_verifier.py`, `/api/fairness/*` | Commitment-only SHA-256 equality; outcome verification remains `INSUFFICIENT_DATA` without authoritative algorithm evidence. Seed preimages are not returned/persisted in modified routes. Independent official vectors are unavailable/not tested. |
| Simulation, strategies, risk, analytics, settings, audit | `backend/app/api/routes/{strategies,settings,analytics}.py` and ORM models | Existing legacy functionality remains, but it is not mapped to the hosted Supabase schema or proven to use Supabase user IDs/ownership. Do not treat its local ORM database as production-ready. |
| Realtime | `frontend/src/components/Dashboard.tsx`; Supabase publication | Local health reports `not_verified`. Hosted publication includes `public.rounds` and `public.simulation_sessions`; prior provider health reported database/replication disconnected. End-to-end subscription/event delivery is not verified. |

## 3. Hosted Supabase inspection (read-only)

Project ref: `lxczixbtysnqklocrqjk`. Catalog queries were run separately after a previous combined query returned only its final result. The hosted public schema contains `profiles`, `rounds`, `fairness_records`, `server_seed_commitments`, `monitoring_events`, `strategies`, `simulation_sessions`, `simulation_bets`, `risk_settings`, and `audit_logs`. The queried policies included self-profile access, owner policies for strategies/risk settings/simulation reads, authenticated read policies for rounds/commitments, and audit self-read. Client grants returned no `anon` table grants; authenticated grants were table-scoped, with service role grants on server tables. `fairness_records` and `monitoring_events` had no client RLS policy in the result. Realtime publication lists `rounds` and `simulation_sessions`.

This was metadata inspection only—not an RLS bypass test, independent-user test, or end-to-end auth query. Existing repository ORM models use legacy table shapes and are **not** proven compatible with the hosted schema. No migration was applied and no production data was changed.

## 4. Security and response hardening

- FastAPI adds request IDs, secure response headers, production HSTS, consistent DB-unavailable response handling, and health/readiness reporting.
- Weak production application JWT secrets are refused at token issue/decode; Vercel runtime is inferred as production for readiness/auth enforcement.
- Supabase Auth is authoritative when configured; server checks remote Auth user identity and ignores user-editable metadata for roles. A profile role lookup uses the caller JWT/RLS and defaults to `user` if unavailable.
- `frontend/next.config.mjs` adds baseline browser security headers/CSP; CSP must be validated against actual deployed assets and integrations before release.
- No full penetration test, dependency audit, CSRF/XSS test suite, or live rate-limit verification has been performed.

## 5. Automated checks run

- Backend: `cd backend && PYTHONPATH=. .venv/bin/python -m pytest -q` — **23 passed**, one Starlette/httpx deprecation warning.
- Frontend: `cd frontend && npm run lint && npx tsc --noEmit && npm run build` — all passed; Next.js 16.5.1 production build completed.
- Root `git diff --check` — passed with no whitespace errors.
- Test-generated `backend/data/test_api.db` was restored; it is not part of the current change set.
- These are local checks only; no hosted or browser acceptance suite ran.

## 6. Production blockers and release gates

1. Configure and validate Vercel variables for frontend Supabase URL/public key, backend Supabase URL/anon key, durable production database URL, and a strong backend secret where applicable. The currently inspected Vercel environment-variable list is empty. Never put a service-role key in frontend configuration.
2. Define and validate backend durable persistence. Existing ORM is not mapped to hosted Supabase. Do not point it at current tables or apply schema migrations until explicit mappings and an isolated PostgreSQL/Supabase-compatible integration test exist.
3. Run Auth validation against real Supabase test users, including invalid/expired sessions, role changes, and two-user isolation. Validate the profile role trigger and ensure every user-owned API path is scoped by the verified Supabase user ID; metadata inspection alone is insufficient.
4. Keep real-money execution disabled. There is no independently validated official operator integration.
5. Provide an authorized source specification and a non-serverless persistent worker deployment; prove idempotent ingestion, restart recovery, and provenance. Until then monitoring is import-only/no-data or unavailable, not live.
6. Restore and verify Realtime database replication; exercise event delivery and RLS with independent users.
7. Run visual and interaction acceptance at 320, 375, 768, 1024, 1440, and 1920 px, including callback/recovery and all control/error states.
8. After configuration/mapping/test work, run a staged deployment, API/DB/auth/worker/Realtime tests, rollback drill, and only then production acceptance. No claim of production readiness is justified now.

## 7. Change inventory

Changed code includes backend health/config/database/main/auth/fairness/history/monitor logic and tests, plus frontend CSP headers, Supabase login/proxy, typed API client, dashboard history controls, and responsive styles. This report is newly added. `git status` and `git diff --stat` provide the exact current working-tree inventory. No commits or deployment URLs were created by this work.
