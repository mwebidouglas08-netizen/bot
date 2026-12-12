# OdiBet monitoring deployment guide

**Partial rollout verified; monitoring is not operational yet.** The dashboard code from PR #14 is in a Vercel production deployment reported `READY` / `PROMOTED` at merge commit `62ddf274`. Both additive OdiBet migrations were applied to the existing Supabase BOT project and schema/RLS/RPC grants were inspected. No persistent worker, cloud profile, Telegram configuration, or live OdiBet observation is deployed. The application remains permission-gated and has no live event data.

## Architecture

- The current Next.js dashboard reads owner-scoped, sanitized rows through the existing Supabase browser client and RLS. Supabase Realtime updates the OdiBet panel, with a 30-second fallback poll.
- A separate persistent container runs Playwright and the observation worker. Do not host this long-running browser in Vercel serverless functions.
- Supabase service-role credentials and Telegram credentials are worker-only secret-manager values. They must never enter browser bundles, YAML literals, logs, or source control. No such worker secrets were created or changed for this rollout.
- The observer only collects allowlisted, visible UI text and recognized visible states. It does not automate sign-in, make claims, perform bets, or read cash balances.

## Before any deployment

### 1. Authorization and discovery

- Obtain and retain the owner's explicit written authorization and confirmation that OdiBet permits this read-only UI observation and cloud-persistent session.
- Supervise discovery from the owner's local browser using `tools/odibet-discovery` and the current README. Confirm the actual page, host, relevant visible evidence, and whether the DOM signal is suitable. Do not invent selectors or rely on static bundle content.
- Do not share credentials or session material. Do not bypass MFA/CAPTCHA/anti-bot checks. Stop if an operator restriction, challenge, or unexpected host is encountered.
- Set the exact approved host and path only after supervised discovery. The browser profile must be provisioned in the cloud through a separately authorized secure process; do not copy local cookies or assume a local profile transfers.

### 2. Database rollout and validation

- Production migrations are already recorded in the BOT project's migration history: Supabase versions `20261212063233` (base) and `20261212063256` (runtime). The matching repository files use those version prefixes.
- Before any further schema release, rehearse on non-production where available; this first rollout was additive and run after inspecting `profiles(id uuid)`, existing migration history, RLS conventions, and the Realtime publication. There was no non-production project/branch available for a rehearsal.
- Post-apply inspection confirmed all nine `odibet_%` tables have RLS enabled, owner-read policies use `owner_id = auth.uid()`, the worker lease table exposes no authenticated policy, service-role-only RPC grants are in place, and seven tables are members of `supabase_realtime`.
- Live RLS cross-user tests and Realtime event delivery have not been run. Supabase reported Realtime `ACTIVE_HEALTHY` but details also showed `db_connected=false` and `replication_connected=false`; preserve the dashboard's polling fallback and investigate before relying on push delivery.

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

### 5. Remaining production release gates

- The merged dashboard release and database schema rollout are complete as noted above; no deployment was made to a worker host.
- Select an authorized persistent worker provider and provision a protected durable volume. The current session has no Render/Railway management connector, so it could not create or verify a worker service.
- Before enabling observation, obtain explicit owner/platform permission, perform supervised discovery, and establish a cloud browser session using a provider-approved sign-in path. Do not copy local Chrome cookies or profile files.
- Deploy `backend/worker.Dockerfile` with `deploy/odibet-worker.render.yaml` only after reviewing the provider plan and session access method. Keep flags and Supabase configuration row false until approvals are verified.
- If Telegram is wanted, configure values privately in the worker secret manager and test to an approved private destination. No Telegram secret or message exists today.
- After activation, verify actual worker heartbeat, last successful observation, manual-auth stops, sanitized events, Realtime/polling behavior, and provider delivery status. Do not claim live integration before genuine observed events and an actual delivered test notification.

## Provider-specific notes

### Vercel dashboard

The dashboard may be released using the application's existing Vercel pipeline after tests and approval. Vercel is only the web dashboard/API environment; never run the persistent Playwright observer there.

### Render background worker

`deploy/odibet-worker.render.yaml` is an optional template. It specifies a Docker background worker and a persistent disk, but does not provision a logged-in OdiBet session. Review Render disk/security/runtime constraints and permissions before syncing. Do not put secrets or an authenticated profile in the repository.

## Verification checklist

- [ ] Written owner and platform authorization recorded.
- [ ] Supervised live UI discovery reviewed; host/path verified, no invented selector.
- [x] Additive base and runtime migrations applied to Supabase BOT in the correct order; migration history confirms both versions.
- [x] Supabase table/RLS/RPC grants/publication metadata inspected after application.
- [x] Production Vercel deployment metadata reports `READY` / `PROMOTED` for merge commit `62ddf274`.
- [x] Local frontend build/lint and backend tests pass on the implementation worktree (see status report for exact counts).
- [ ] Live authenticated dashboard data and Realtime push verified end-to-end; database tables currently contain no OdiBet events, and Supabase health detail flags replication disconnected.
- [ ] Windows setup scripts validated on Windows.
- [ ] Owner/platform observation authorization and supervised live UI discovery complete.
- [ ] Persistent profile/session access authorized and provisioned through an approved cloud process.
- [ ] Persistent worker service deployed and actual heartbeat/recovery verified.
- [ ] Telegram private-destination test succeeds, if enabled.
- [x] Claims remain disabled; real-money betting remains disabled.
- [x] Account credit is not inferred from announcements; only authoritative evidence is eligible for verification.

See `ODIBET_IMPLEMENTATION_STATUS.md` and `ODIBET_OPERATIONS_RUNBOOK.md` for current state and owner actions.
