# OdiBet monitoring implementation status

**Updated:** 2026-12-11 (UTC)
**Branch:** `arena/849c16b7-bot`
**Production status:** Not deployed; no live OdiBet session was opened.

## Status at a glance

| Area | Status | Evidence / limitation |
|---|---|---|
| Repository integration | **IMPLEMENTED** | Read-only observer, worker orchestration, Supabase store, notification outbox, and dashboard panel are in this branch. |
| Automated checks | **TESTED** | Backend suite: 60 passed, 2 skipped. Focused OdiBet/discovery tests: 25 passed and 7 subtests passed. Frontend production build and ESLint both pass. |
| OdiBet selectors and actual promotions | **BLOCKED** | No supervised owner-authorized site session was accessed. UI findings/selectors are not claimed. Current observer collects allowlisted visible DOM text and uses conservative text classification. |
| Supabase migration | **IMPLEMENTED / SYNTAX PARSED / NOT DATABASE VALIDATED** | Both additive SQL files passed PostgreSQL grammar parsing (`pglast`: 30 base and 51 runtime statements); neither was run against a database or applied. Base migration must precede the runtime migration. |
| Notifications | **IMPLEMENTED / NOT LIVE VERIFIED** | Telegram outbox sender and retry/backoff code plus dashboard records exist; no provider delivery was attempted. |
| Dashboard | **IMPLEMENTED / NOT LIVE VERIFIED** | Uses the existing signed-in Supabase browser client, owner-scoped RLS queries, Realtime subscriptions, and fallback polling. Requires migrations and Supabase Realtime publication. |
| Worker hosting | **IMPLEMENTED / NOT DEPLOYED** | Docker worker and disabled-by-default Render background-worker template exist. No cloud worker, persistent profile, or credentials configured. |
| Account-credit verification | **BLOCKED** | No authoritative account-ledger evidence was obtained. No balance, claim outcome, or credit is inferred from announcements. |
| Claims / real-money betting | **DISABLED** | No claim automation is implemented; real-money betting remains disabled. Permission flags are required before observation. |
| Windows setup | **IMPLEMENTED / NOT WINDOWS TESTED** | CMD and PowerShell setup scripts are present; Linux environment cannot verify them on Windows. |
| Deployment | **NOT DEPLOYED** | Existing production deployment metadata from prior review is unrelated to this branch and does not include these changes. No deployment was initiated. |

## Implemented in this branch

- Shared visible-DOM extraction and sanitized promotion evidence helpers.
- Conservative Rain and Free Bet announcement classification, event fingerprints, confidence, lifecycle state changes, and deduplication.
- Persistent-profile Playwright observer restricted to an explicitly configured HTTPS host; login expiry, access challenges, closed pages, and unexpected hosts stop or degrade observation for manual action. It does not sign in, click claims, bypass protections, or collect credentials.
- Worker lifecycle with explicit opt-in environment gates, a per-owner lease, status/heartbeat fields, reconnect backoff, error codes, and clean shutdown.
- Additive Supabase SQL for configurations, state history, error/audit history, leases, and Telegram retry/claim RPCs and RLS policies.
- Telegram notification sender/outbox retry logic and dashboard notifications.
- Dashboard OdiBet panel with event, notification, worker, health, and confirmed-credit views; no cash balance read.
- Separate Docker worker and opt-in Render blueprint template.

## Tests executed

- `PYTHONPATH=backend .venv/bin/pytest -q backend/tests`: **60 passed, 2 skipped** (one pre-existing Starlette/httpx deprecation warning).
- Focused suite `backend/tests/test_odibet_monitoring.py backend/tests/test_odibet_worker.py backend/tests/test_odibet_monitoring_migration.py tools/odibet-discovery/test_readonly_chrome_discovery.py`: **25 passed, 7 subtests passed**.
- Python `compileall` passed for monitoring and discovery modules.
- `npm run build` and `npm run lint` in `frontend/`: both passed.
- PostgreSQL grammar parser accepted 30 base-migration and 51 runtime-migration statements. This is syntax parsing only, not a live schema/migration rehearsal.
- These are synthetic/local code checks only. They do not verify a live OdiBet session, live notification delivery, database migration execution, Windows behavior, or deployment.

## Production dashboard / worker status

- **Supabase:** prior health check reported existing services as healthy. OdiBet migrations were not applied; current OdiBet database state is therefore not validated.
- **Dashboard:** new panel is source code on this branch; not released to production.
- **Worker:** not running and not deployed.
- **Browser/authentication:** no cloud browser profile exists; authentication state is unknown.
- **Telegram:** not configured and no message sent.
- **Credits:** none verified.

## Remaining gates

1. Confirm in writing that OdiBet permits the intended automated UI observation, and that the owner authorizes their own cloud-session profile. Do not provide secrets in chat.
2. Run supervised, local, read-only discovery and review the actual candidate UI evidence before setting any host allowlist. Never bypass CAPTCHA, MFA, or anti-bot protections.
3. Review and validate both additive migrations against an authorized non-production Supabase project; apply the base migration first, then runtime migration. Production application requires a separate explicit approval.
4. Run final frontend build/lint and the full backend suite after final edits.
5. Set up a persistent worker host with a protected durable volume and manually provisioned authorized session. Do not copy local browser cookies/profile to cloud or expose them to the repository.
6. Configure Telegram only with explicit owner consent, then test on a private test destination. Never log bot token or chat credentials.
7. Deploy only after approval and verify actual deployment/worker status using the provider dashboards.
