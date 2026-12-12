# OdiBet monitoring operations runbook

**Scope:** read-only observation and notifications. No automated claims or real-money actions.

## Safety rules

- Run only after the account owner has confirmed that OdiBet allows automated UI observation and authorized this environment in writing.
- Never provide passwords, MFA codes, cookies, session tokens, or unrelated account data to the worker or chat. The worker must never automate login or bypass MFA, CAPTCHA, anti-bot controls, or operator restrictions.
- Use an operator-supervised browser/profile provisioning process approved by OdiBet. Do not transfer a personal/local Chrome profile or cookies to cloud hosting unless the platform has explicitly approved that session arrangement.
- A promotion announcement is not a claim confirmation or account credit. Only an authoritative account-ledger record can verify credit. Cash balance is not read.
- `ODIBET_MONITOR_ENABLED`, `ODIBET_OBSERVATION_AUTHORIZED`, and `ODIBET_CLOUD_SESSION_AUTHORIZED` default to false. Keep them false until the required independent approvals are recorded.
- The worker is a long-running container, never a Vercel function.

## Prerequisites / configuration

Use a private secret manager and a persistent encrypted disk supplied by the worker host. Do not put secret values in YAML, Git, chat, image layers, or logs.

Required environment variables:

| Variable | Description |
|---|---|
| `ODIBET_MONITOR_ENABLED` | `true` only after all authorization and migration gates are passed; otherwise `false`. |
| `ODIBET_OBSERVATION_AUTHORIZED` | Explicit owner/operator authorization for the observation itself. |
| `ODIBET_CLOUD_SESSION_AUTHORIZED` | Separate affirmative authorization for the persistent cloud browser session. |
| `ODIBET_OWNER_ID` | Owner's Supabase UUID, set privately. |
| `ODIBET_WORKER_ID` | Optional stable UUID for this worker instance. A random UUID is generated otherwise. |
| `ODIBET_AVIATOR_URL` | Exact HTTPS Aviator page URL after supervised discovery. |
| `ODIBET_ALLOWED_HOSTS` | Comma-separated exact hostname allowlist. Avoid wildcard domains. |
| `ODIBET_PROFILE_DIR` | Absolute path on the host's durable private volume, e.g. `/var/lib/odibet/profile`. |
| `SUPABASE_URL` | Supabase project URL. |
| `SUPABASE_SERVICE_ROLE_KEY` | Worker-only secret manager value. Never expose to frontend/browser or logs. |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Optional; configure both only with owner consent. Do not enable if either is absent. |
| `ODIBET_POLL_SECONDS` | Optional 0.5–30; default 1.5 seconds. Confirm acceptable rate with OdiBet before setting. |
| `ODIBET_LEASE_SECONDS` | Optional 30–300; default 90 seconds. |
| `ODIBET_MAX_RECONNECTS` | Optional 1–10; default 5. |

The Render YAML is a **template**, and intentionally sets all three gates to false. Review it against the current Render plan/runtime. Do not sync or deploy as an automatic production change.

The worker also fails closed unless `odibet_monitor_configurations` has an owner row with all three booleans true (`monitor_enabled`, `observation_authorized`, and `cloud_session_authorized`). Configure that row only through an approved trusted operator/database procedure after the written approvals; authenticated dashboard users have read-only access, and no UI toggle is provided. `notification_channels` must explicitly include `dashboard` and/or `telegram` as desired. Leave all flags false by default.

## Database migration procedure

The production schema rollout has already been applied to Supabase BOT using the connected Supabase migration operation, after inspecting the existing `profiles(id uuid)` schema and verifying no OdiBet tables existed. Supabase migration history records `20261212063233` (`20261211131500_odibet_readonly_monitoring`) followed by `20261212063256` (`20261211150000_odibet_worker_runtime`). The repo copies are named `supabase/migrations/20261212063233_odibet_readonly_monitoring.sql` and `supabase/migrations/20261212063256_odibet_worker_runtime.sql` so the local migration prefixes match the deployed versions.

The applied schema was inspected after rollout: all nine OdiBet tables have RLS enabled; owner-readable policies filter on `auth.uid()`; the lease table has no authenticated policy; the lease and notification RPCs are executable only by `service_role`; and seven tables are in the Supabase Realtime publication. No non-production rehearsal was available. Realtime service health was active, but its detail response reported database/replication connection flags as false, so test live subscriptions and retain polling fallback.

For future schema changes:
1. Back up the authorized database and review access policies, publication membership, and expected base schema.
2. Validate changes against non-production where available; the production rollout above was additive and remains documented in Supabase migration history.
3. Confirm authenticated users can read only rows where `owner_id = auth.uid()`; service-role credentials remain server-side.
4. Re-test lease acquisition/release and notification claim/finish RPCs and Realtime publication membership.
5. Do not set any OdiBet authorization flags or create an enabled configuration row before the owner/platform permissions and cloud session are approved.

## Startup

1. Confirm written authorization, migration state, host allowlist, persistent disk, and secret-manager configuration.
2. Provision/re-authenticate the approved profile under the provider's secure operational process. If that process requires a challenge, stop and complete it manually under the approved process; the worker will not solve it.
3. Start the container using `backend/worker.Dockerfile` on a supported persistent background-worker service. Do not run it as a serverless function.
4. Only then set all three explicit permission gates to `true` and restart.
5. Check logs for safe codes only: `worker_starting`, `worker_stopped`; never enable verbose browser/network tracing that captures secrets or full page content.

## Health checks

In the existing signed-in dashboard, open **OdiBet Monitor** and inspect:

- Worker state: `observing` means the worker's most recent browser observation completed; it is not proof the UI is complete or OdiBet endorses the feed.
- Authentication state: `valid`, `reauth_required`, `blocked`, or `unknown`.
- Last heartbeat and successful observation time.
- Reconnect count, safe error codes, Realtime status, and fallback refresh time.
- Separate Rain and Free Bet announcement rows and their evidence confidence.
- Notification outbox status. `delivered` means the notification provider accepted the request, not that a human read it.
- Credit verification rows only if authoritative account-ledger evidence is separately captured through an approved process. No such capture path is enabled by this worker.

## Recovery / incident actions

| Symptom | Action |
|---|---|
| `reauth_required` | Stop observation. Owner manually reauthenticates in the approved environment. Restart only after confirming a valid session. |
| `access_challenge` / `unexpected_host` | Keep worker stopped; do not retry or bypass. Investigate manually and confirm the URL/host policy. |
| `worker_lease_busy` | Check for an existing worker before starting another. Never delete/override a live lease without confirming process status. |
| `browser_disconnected` | Worker retries with exponential backoff up to configured reconnect limit. Check host/container/disk health, then restart after diagnosis. |
| `worker_cycle_failed` | Review safe error category and dependency health. Do not enable raw exception logging; investigate with sanitized diagnostics. |
| Telegram `telegram_timeout` / `telegram_network_error` | Outbox retries with bounded backoff. Verify provider/network status and secret-manager configuration; do not expose the token. |
| Delivery `failed` after max attempts | Inspect safe error code, test privately, then requeue only through an audited operator process. |
| Dashboard says schema missing | Confirm migration order and target project. Do not patch around missing tables with elevated frontend credentials. |
| Realtime disconnected | Check Supabase Realtime/publication settings; the UI falls back to 30-second polling. |

## Shutdown and rollback

- Set `ODIBET_MONITOR_ENABLED=false` and stop the worker. Graceful SIGTERM/SIGINT releases its lease and records stop status when the database is available.
- If it will not stop, stop the container through the provider. The lease expires after its configured duration; verify the old worker is not active before bringing up a replacement.
- For code rollback, deploy the prior known-good application/worker image. Do not drop additive tables or roll back production schema without an approved database rollback plan and backup.
- Revoke the worker's service-role key through the secret manager if exposure is suspected; this requires rotation in Supabase and reconfiguration of trusted services.

## Incident response

Immediately disable the monitor and preserve sanitized timestamps/error codes if any credentials, cookies, raw page data, or out-of-scope personal data appear in logs/storage. Restrict access, rotate affected secrets through the appropriate providers, and notify the owner/operator. Do not copy sensitive evidence into the issue tracker or chat.
