# OdiBet monitoring deployment guide

**Deployment state: NOT DEPLOYED.** This document is a gated procedure, not evidence of a production rollout. No live OdiBet login, production migration, provider configuration, or worker deployment was performed.

## Architecture

- The current Next.js dashboard reads owner-scoped, sanitized rows through the existing Supabase browser client and RLS. Supabase Realtime updates the OdiBet panel, with a 30-second fallback poll.
- A separate persistent container runs Playwright and the observation worker. Do not host this long-running browser in Vercel serverless functions.
- Supabase service-role credentials and Telegram credentials are worker-only secret-manager values. They must never enter browser bundles, YAML literals, logs, or source control.
- The observer only collects allowlisted, visible UI text and recognized visible states. It does not automate sign-in, make claims, perform bets, or read cash balances.

## Before any deployment

### 1. Authorization and discovery

- Obtain and retain the owner's explicit written authorization and confirmation that OdiBet permits this read-only UI observation and cloud-persistent session.
- Supervise discovery from the owner's local browser using `tools/odibet-discovery` and the current README. Confirm the actual page, host, relevant visible evidence, and whether the DOM signal is suitable. Do not invent selectors or rely on static bundle content.
- Do not share credentials or session material. Do not bypass MFA/CAPTCHA/anti-bot checks. Stop if an operator restriction, challenge, or unexpected host is encountered.
- Set the exact approved host and path only after supervised discovery. The browser profile must be provisioned in the cloud through a separately authorized secure process; do not copy local cookies or assume a local profile transfers.

### 2. Validate database changes

- Review both migration files against the target database schema and run the included SQL tests/parser or a non-production migration rehearsal.
- Apply the base migration `20261211131500_odibet_readonly_monitoring.sql` before `20261211150000_odibet_worker_runtime.sql`.
- Validate RLS isolation using two test owners, service-role write scope, lease concurrency, notification retries/dead letters, and Realtime publication.
- Capture migration results and rollback/backup plan. Production migration needs explicit approval; no migration in this change has been applied.

### 3. Validate code

From repository root:

```sh
PYTHONPATH=backend .venv/bin/pytest -q backend/tests
cd frontend && npm run build && npm run lint
```

Run Windows `setup.cmd` and `setup.ps1` on supported Windows versions. The worker image must be built/tested for the chosen host and durable disk. Run a synthetic end-to-end test with a fixture observer and a private test notification destination. No live OdiBet browser test should run without the authorization gates.

### 4. Configure non-production first

1. Deploy dashboard code to a non-production environment, using the existing Supabase user auth client.
2. Configure the persistent worker service from `backend/worker.Dockerfile`; Render example is `deploy/odibet-worker.render.yaml`. Review plan support and configure the persistent disk. The template has gates disabled and no secrets.
3. Set secrets privately: Supabase project URL and service-role key, owner UUID, exact Aviator URL/host list, persistent profile directory, and optional Telegram settings.
4. Keep all permission flags false until approvals and cloud profile provisioning are independently verified. The matching owner row in `odibet_monitor_configurations` must also remain false; only a trusted operator can set it after approval. Choose notification channels explicitly in that row.
5. Test lock contention, startup/shutdown, manual reauth, host mismatch, outbox retry/dead-letter, dashboard RLS, Realtime and fallback polling.
6. Verify that logs and dashboard do not contain credentials, browser cookies, raw page content, or cash balances.

### 5. Production release (approval required)

- Obtain separate approval for production database migrations and application release.
- Apply additive migrations in the correct order during an approved window.
- Release dashboard through the established CI/CD workflow; this branch is not production code until released.
- Deploy the dedicated persistent worker with the profile volume and secrets. Start with gates disabled and confirm the deployed service and environment.
- Only with explicit owner authorization set `ODIBET_MONITOR_ENABLED=true`, `ODIBET_OBSERVATION_AUTHORIZED=true`, and `ODIBET_CLOUD_SESSION_AUTHORIZED=true`; restart once.
- Monitor status for at least one agreed observation interval, verify worker heartbeat and last successful observation, inspect only sanitized events, and test delivery on an approved private destination.
- Record provider deployment IDs, image commit, migration identifiers, worker health, notification status, and approval references in the operational record. Do not claim success without these artifacts.

## Provider-specific notes

### Vercel dashboard

The dashboard may be released using the application's existing Vercel pipeline after tests and approval. Vercel is only the web dashboard/API environment; never run the persistent Playwright observer there.

### Render background worker

`deploy/odibet-worker.render.yaml` is an optional template. It specifies a Docker background worker and a persistent disk, but does not provision a logged-in OdiBet session. Review Render disk/security/runtime constraints and permissions before syncing. Do not put secrets or an authenticated profile in the repository.

## Verification checklist

- [ ] Written owner and platform authorization recorded.
- [ ] Supervised live UI discovery reviewed; host/path verified, no invented selector.
- [ ] Both migrations validated and approved; base precedes runtime migration.
- [ ] RLS checked for owner isolation and service-role isolation.
- [ ] Dashboard build/lint and full backend tests pass on final commit.
- [ ] Windows setup scripts validated on Windows.
- [ ] Persistent profile volume/session provisioning authorized and validated.
- [ ] Worker lease, reauth stop, health/recovery and shutdown tests pass.
- [ ] Telegram private-destination test succeeds, if enabled.
- [ ] Production dashboard and worker deployment IDs and actual status recorded.
- [ ] Claims remain disabled; real-money betting remains disabled.
- [ ] Account credit claims only from authoritative ledger evidence.

At the time of writing, none of the external/live verification boxes is asserted complete. See `ODIBET_IMPLEMENTATION_STATUS.md` and `ODIBET_OPERATIONS_RUNBOOK.md`.
