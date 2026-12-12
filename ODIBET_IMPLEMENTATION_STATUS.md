# OdiBet monitoring implementation status

**Updated:** 2026-12-11 (UTC)
**Active work branch:** `arena/849c16b7-bot`
**Merged source commit:** `c52037e` (PR #14; merge commit `62ddf274`)
**Current live state:** Vercel production deployment is READY at merge commit `62ddf274`; OdiBet database schema is installed; no worker is deployed or running and no live OdiBet session was accessed.

## Status at a glance

| Feature | Implementation | Tests | Live verification | Deployment / blocker |
|---|---|---|---|---|
| Rain / Free Bet detector | **IMPLEMENTED** | **TESTED** with synthetic evidence | **BLOCKED** pending owner-supervised live discovery | No live announcement has been observed. Current text classifier does not establish real UI selectors or exact event identity semantics. |
| Visible DOM monitor | **IMPLEMENTED** with mutation-triggered scanning and host allowlist | **TESTED** with fake frames; no real browser/OdiBet session | **BLOCKED** | Must validate actual visible layout and authorized session with the owner. |
| Persistent worker lifecycle | **IMPLEMENTED**: opt-in gates, lease, heartbeat, reconnect, auth/challenge stop | **TESTED** with fake observer/store including reconnect exhaustion and lease loss | **BLOCKED** | Docker/Render template only; no approved persistent cloud browser/profile or worker service is deployed. |
| Supabase event / status schema | **IMPLEMENTED / DEPLOYED** | Migration files parsed and successfully executed against the existing BOT project; schema/RLS/RPC grants checked | **LIVE VERIFIED** at schema level | Live schema exists and tables are empty. No non-production rehearsal was available. |
| Telegram and dashboard notifications | **IMPLEMENTED** with dedupe and bounded retry | **TESTED** with synthetic sender/outbox | **BLOCKED**: no Telegram destination configured and no message sent | No secret values were created or changed. |
| Dashboard | **IMPLEMENTED / DEPLOYED** in the READY Vercel production build from PR #14 | Local Next build and ESLint passed; GitHub CI frontend check passed | Deployment metadata **LIVE VERIFIED**; authenticated data rendering/Realtime delivery not E2E verified | The database tables now exist; currently there is no worker/event data. Supabase reports Realtime service healthy but replication connection flags false, so polling remains the fallback. |
| Account credit verification | **IMPLEMENTED** as a conservative validator/store contract | **TESTED** with synthetic and rejected-cash/fixture evidence | **BLOCKED**: no authoritative account-ledger evidence | No award or promotional balance is claimed. |
| Claims / real-money betting | **DISABLED** | N/A | **BLOCKED** by policy/authorization | No claim action exists; real-money betting remains disabled. |
| Windows discovery setup | **IMPLEMENTED** | Linux-side helper tests pass | **BLOCKED** for Windows/live site | Must run on the owner’s Windows machine after confirming observation is allowed. |

## Production checks completed

- **Vercel:** production deployment `dpl_G3EyZHvDZNBvMz1SB5Byet3mditU` for project `bot` reports `READY` / `PROMOTED`, source commit `62ddf274`. A branch preview for the merged implementation also reported `READY`. This verifies deployment metadata, not a signed-in dashboard-to-Supabase end-to-end user session.
- **Supabase project BOT (`lxczixbtysnqklocrqjk`):** existing `profiles.id` is UUID and references `auth.users`; the expected base tables were absent before rollout. Both additive migrations have now been applied and appear in migration history as versions `20261212063233` (`20261211131500_odibet_readonly_monitoring`) and `20261212063256` (`20261211150000_odibet_worker_runtime`).
- **Database security check:** all nine `odibet_%` tables have RLS enabled. Authenticated policies are owner-filtered (`owner_id = auth.uid()`); lease table has no authenticated policy. Lease/notification RPCs are executable by `service_role` only, not `anon` or `authenticated`.
- **Realtime:** seven OdiBet tables are in `supabase_realtime`. Supabase health listed the Realtime service `ACTIVE_HEALTHY`, while detail flags showed `db_connected=false` and `replication_connected=false`; actual push delivery is not verified and the dashboard’s 30-second polling fallback remains important.
- **Worker hosting:** no Render/Railway connector or deployed service was available to this session. No worker profile, service secrets, or Telegram credentials were configured.
- **OdiBet:** no actual account/session was accessed; there are no live promotion records or verified credits.

## Code delivered

- Shared allowlisted visible-DOM collector, sanitized evidence, and conservative Rain/Free Bet classification.
- Playwright persistent-profile observer with mutation observation; only an explicit HTTPS hostname is accepted. Login expiry, challenges, unexpected hosts, and browser failures pause/stop for manual intervention. It does not sign in, click claims, bypass protections, or read cash balances.
- Worker entry point, explicit environment and Supabase configuration gates, per-owner lease, heartbeat, process/browser status, bounded retry/recovery, notification outbox, and safe error codes.
- Additive Supabase schema, owner RLS, Realtime publication entries, and service-role-only lease/outbox RPCs.
- Owner-scoped dashboard panel using the existing Supabase Auth client, Supabase Realtime subscriptions, and fallback polling.
- Telegram transport and retry tracking. Delivery is **not** live-verified.
- Separate Docker and Render background-worker templates, disabled by default.

## Test results on current worktree

The most recent run before the last documentation/name synchronization:

- Backend: **66 passed, 2 skipped**, one existing Starlette/httpx deprecation warning.
- Worker entry smoke test: exits with the expected `monitor_disabled` code when no opt-in configuration/secrets are present; worker remains stopped.
- Frontend: `npm run build` and `npm run lint` passed.
- Python compile check passed.
- PostgreSQL grammar parser accepted both SQL files; importantly, both files were then executed by Supabase against the existing project and their schema/RLS/RPC state was inspected.
- These automated checks are local/synthetic except the explicit Supabase schema application/inspection and Vercel deployment metadata. They do **not** prove live OdiBet detection or Telegram delivery.

## Exact remaining owner actions

1. Confirm in writing that OdiBet permits read-only automated UI observation and separately permits using a persistent cloud browser session. If not permitted, do not enable the worker; use an owner-operated/manual notification path only.
2. On Windows, run the commands in `tools/odibet-discovery/README.md`: `tools\odibet-discovery\setup.cmd` (CMD) or `& .\tools\odibet-discovery\setup.ps1` (PowerShell); launch a dedicated Chrome profile with CDP bound to `127.0.0.1`; manually sign in and navigate to Aviator; run the helper’s hostname-only listing and then the selected `--page-index N` command. Review/redact its JSONL locally before sharing. Do not send credentials, cookies, or MFA codes.
3. Review actual live evidence to establish permitted host/path, visible message structure, stable ID/timestamp availability, Rain/Free Bet state vocabulary, and permitted monitoring cadence. No selector or distinct repeated-announcement semantics are claimed from the compiled bundle.
4. Choose an approved persistent hosting/browser access approach. The local profile must not simply be copied to cloud. No provider session or profile exists currently.
5. If Telegram is desired, set the token/chat ID in the worker provider’s secret manager and explicitly enable the Telegram channel only after approval. Test to a private destination.

**Do not enable `ODIBET_MONITOR_ENABLED`, `ODIBET_OBSERVATION_AUTHORIZED`, or `ODIBET_CLOUD_SESSION_AUTHORIZED` until the above gates are satisfied.** The corresponding Supabase configuration row also defaults closed and no authorization row has been created.
