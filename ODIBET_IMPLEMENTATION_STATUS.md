# ODiBet Monitoring — Implementation Status

**Updated:** 2026-12-11
**Branch:** `arena/849c16b7-bot`
**Overall:** Preparatory read-only foundation only. Not connected to ODiBet, not deployed, and not 24/7 operational.

## What works in this checkout

- Existing report and Chrome helper were re-read; the tracked compiled Aviator bundle was inspected without execution.
- A generic, conservative promotion detection module accepts explicit visible evidence, distinguishes structured Rain/TicketRain and Free Bet evidence, ignores ordinary chat, records confidence/state/source, and produces deterministic SHA-256 event IDs.
- Non-live sources (static bundle, fixtures, simulation, historical import) cannot enter the live notification/persistence path.
- A dashboard notification outbox primitive and duplicate-key protection are prepared. The Supabase adapter uses owner/event uniqueness and only persists live UI events.
- Credit verification is a separate module and requires live account-UI Free Bet entry evidence, an entry identifier, positive amount, currency/value unit, and an explicit ledger state. Claim-button/toast evidence is insufficient.
- An additive Supabase migration draft includes RLS-protected owner-scoped event, notification, credit-verification, and worker-status tables. It is not applied to any project.
- The existing dashboard has an OdiBet tab, explicitly marked disconnected and not a live feed.

## Verification completed in this checkout

- Python compilation of the OdiBet package, focused tests, migration invariant test, and Chrome discovery helper: passed.
- Read-only Chrome helper unit tests: **3 passed**; the helper's CDP connection attempt still failed because no sandbox Chrome process/endpoint was available.
- Focused monitoring and migration tests: **13 passed**.
- Full existing backend test suite: **52 passed, 2 skipped**. One existing Starlette/httpx deprecation warning was emitted.
- Frontend ESLint: passed.
- Frontend optimized Next.js production build and TypeScript check: passed.
- `git diff --check`: passed.
- The migration received static invariant checks only. It has **not** been run against PostgreSQL/Supabase or applied to any project.
- No browser observation, live integration, production database, or deployment test has been performed.

## What remains unimplemented

- No authorized live OdiBet/Chrome observation, stable live selectors, true announcement classification, or eligibility/expiry semantics.
- No continuous browser monitor, cloud worker process, secret manager/profile encryption, worker lease, crash recovery, or reconnect loop.
- No FastAPI read/status/event endpoints for OdiBet and no dynamic dashboard-to-Supabase event queries; the new dashboard panel is currently a truthful disconnected placeholder.
- No external notification delivery provider; current service only prepares/deduplicates a dashboard outbox record. No destination was supplied/configured.
- No account-side Free Bet UI/ledger observation and no confirmed awarded credit.
- No claim attempt or automated claim module, by design.
- No production DB migration, worker deployment, or Vercel/Railway/Render configuration change.

## Manual actions required from the account owner

1. Obtain ODiBet's permission for supervised automated UI observation and for cloud-hosted browser use. Ask separately about scripted claims; do not infer permission from the compiled bundle.
2. On Windows, set up a dedicated Chrome profile with CDP bound to loopback as documented in `tools/odibet-discovery/README.md`; manually sign in and navigate to Aviator. Do not send credentials or session files.
3. Run the read-only helper locally. The agent sandbox cannot reach the laptop's Chrome. Review JSONL locally and provide only redacted promotion text/DOM notes if authorized.
4. Identify the account's Free Bets/Rewards ledger and the visible evidence needed to correlate a promotion and awarded amount.
5. Choose a notification destination and approve a persistent hosting region/provider, encrypted persistent storage, and operating budget.

## Permission and deployment state

- ODiBet automated-observation permission: **unknown/not established**.
- Automated-claim permission: **unknown/not established; claiming disabled and unimplemented**.
- Worker deployment: **not deployed**.
- 24/7 operation while laptop is off: **not operational**. It requires a separately deployed persistent worker after policy/session validation.
- Supabase migration: **draft only; not applied**.
- Production dashboard configuration: **unchanged**.
- `REAL_MONEY_ENABLED`: remains false; no betting behavior changed.

## Deployment requirements before any production launch

- Written ODiBet permission, approved cloud-session process, and an owner-supervised live discovery result.
- Authorized staging project for applying/testing the migration and RLS; production approval before applying it there.
- A distinct one-replica Railway/Render worker service, Playwright Chromium image, persistent encrypted storage, secret manager, restart policy, health checks, and manual reauthentication alert path.
- Owner-scoped event/read APIs and dashboard Realtime/polling implementation; notification delivery state and provider integration; migration and lease/recovery tests.
- Staging tests for auth expiry, RLS isolation, idempotent replay, duplicate workers, restarts, crashes, and error handling.
- No unattended claim workflow unless and until separately authorized and independently credit-verified.
