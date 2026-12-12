# ODiBet Aviator Monitoring — Architecture and Safety Gates

**State:** Preparatory read-only foundation; no live ODiBet worker is connected.
**Last reviewed:** 2026-12-11

## 1. Current facts and boundaries

- Repository and live Supabase schema/RLS were inspected. The prior report is `ODIBET_DISCOVERY_REPORT.md`.
- The tracked Aviator bundle contains static Rain/TicketRain and Free Bet UI clues, but its provenance and correspondence to the current ODiBet page are unverified. Static strings are not a live DOM contract or an automation permission.
- The supervised Chrome helper was attempted in the sandbox, but no Chrome/Chromium process or local CDP endpoint existed. `127.0.0.1` here is the sandbox, not the user's Windows laptop. No account page was accessed.
- Written permission for automated UI observation, cloud login, or claiming has not been established. Claiming remains disabled and is not implemented.
- The new backend detection/outbox/verification modules are pure, transport-independent primitives. They are not currently wired to a browser session, production database, external notification provider, or background worker.
- The Supabase migration in this change is an additive artifact only. It has **not** been applied to the connected project. The dashboard OdiBet tab is deliberately a disconnected/status placeholder and has no live event reads.

## 2. Target architecture after authorization

```text
Owner's Windows Chrome (discovery only; manually authenticated)
          │ local loopback CDP, visible DOM only
          ▼
Read-only Playwright observer ──► normalizer/classifier ──► event dedupe
          │                                                      │
          │ no clicks, network hooks, or session export           ├──► Supabase promotion event log
          │                                                      ├──► dashboard notification outbox
          └──► manual review / redacted discovery evidence        └──► FastAPI read/status APIs
                                                                         │
Vercel Next.js dashboard ◄──── Supabase Auth + owner RLS/Realtime ────────┘

Later, if cloud browser use is allowed:
Railway or Render persistent worker ─ Playwright Chromium ─ encrypted restricted profile
```

Vercel remains the existing dashboard/API deployment, not the continuous browser process. The existing Railway/Render files describe the Aviator API service only. A distinct persistent worker service must be designed and approved; no current deployment configuration launches an ODiBet browser.

## 3. Components prepared in this change

### 3.1 Browser discovery / chat observer

`tools/odibet-discovery/readonly_chrome_discovery.py` attaches to an already-open Chrome CDP endpoint on loopback. The owner signs in and navigates manually. It polls only visible DOM in the selected foreground tab and visible frames, emits redacted promotion candidates and structural hints to local JSONL, and never clicks, types, navigates, reads cookies/storage, screenshots, or reads network traffic.

The helper is for owner-supervised discovery and does not run in FastAPI, Railway, Render, Vercel, or continuously. It must not be pointed at a cloud profile or used until OdiBet permits the observation method.

### 3.2 Promotion detector

`backend/app/services/odibet_monitoring/detector.py` consumes a small `VisibleEvidence` contract and returns a promotion candidate or no event. It is intentionally conservative:

- Structured visible message types `RAIN` / `TICKET_RAIN` and `FREE_BET` are preferred.
- Text-only fallbacks require announcement-like Rain or Free Bet language. The word `rain` alone and ordinary references such as “free bets are fun” do not create an event.
- Ambiguous mixed text is rejected rather than labelled as a promotion.
- States are `announced`, `available`, `claimed`, `expired`, `unavailable`, or `unknown`. A disabled claim control alone yields `unknown`; no eligibility is inferred from an announcement.
- Confidence and identity quality are explicit. Stable visible IDs produce a namespaced SHA-256 event ID. The fallback uses normalized display text and visible timestamp and is labeled `fingerprint_only`; it is not a safe basis for an automatic action.
- The source marker remains explicit (`live_ui`, `static_bundle`, `historical_import`, `simulated`, `fixture`). Only `live_ui` events are eligible for the in-app notification path or live persistence adapter. Fixtures and bundle strings never become live events.

These are generic policies to unit-test, not claims that the actual ODiBet chat uses those DOM/message fields. Real selectors and phrase rules must be adjusted only after permitted live inspection.

### 3.3 Event persistence and deduplication

`SupabaseOdiBetStore` is a worker-only adapter using the existing server-side Supabase service client. It rejects non-live events for the live event table, hashes account-ledger entry IDs, inserts event records with `owner_id + event_id` conflict protection, and upserts one sanitized worker-status row per owner. It contains no browser credentials and is not called by an active worker today.

The additive migration creates:

- `odibet_promotion_events`: source, type, state, confidence, hashed event identifier, sanitized display text, visible/expiry timestamps, minimal evidence; unique per owner/event.
- `odibet_notifications`: dashboard outbox with status and unique owner/event/channel key.
- `odibet_credit_verifications`: separate account-side credit evidence; raw account entry IDs are not stored.
- `odibet_worker_status`: heartbeat, browser/auth state and safe error category only. No profile, cookies, tokens, passwords, or page dumps.

All tables enable RLS; authenticated clients receive owner-scoped read-only access; trusted worker writes use server-side service credentials. Realtime publication is limited to these owner-readable, sanitized tables. The migration has static invariant tests only; it has not been SQL-parser-validated, executed against PostgreSQL, or applied to staging or production.

A multi-replica lease/leader-election mechanism is not implemented. Before any multi-worker deployment, add and test an atomic owner-scoped database lease/advisory-lock mechanism. Until then the future worker must be capped at one replica.

### 3.4 Notification service

`NotificationService` creates a deduplicated in-app dashboard notification only for a new, medium/high-confidence, live Rain/Free Bet announcement in `announced` or explicitly `available` state. It refuses fixture/static/simulated sources and claimed/expired/unavailable records.

Current implementation supports outbox preparation and dedupe (in-memory for tests; Supabase table adapter for trusted persistence). It does **not** deliver email, SMS, Telegram, or push notifications; no destination/channel was selected or configured. A future dashboard delivery consumer should use Supabase Realtime or authenticated polling and update delivery state idempotently. Do not call an announcement “eligible” in the sense of account entitlement unless ODiBet visibly confirms eligibility.

### 3.5 Account-credit verifier

`credit_verification.py` accepts an explicit account-UI evidence object and confirms credit only when it is live UI evidence with a visible ledger entry ID, positive amount, currency/value unit, `free_bet` value type, and explicit active/available/expired state. It rejects fixtures, cash, button clicks, and toast-only evidence. It reads no account itself and is not connected to an ODiBet page.

No claim-attempt table or claim module is included. If later authorized, claim attempts, operator acceptance, and verified account credits must be separate records and transitions.

## 4. Event and notification sequence

1. Observer sees a visible chat message and passes only redacted text/IDs/timestamps/status hints to the detector.
2. Detector rejects ordinary chat and low-specificity words; if unsure, it returns no promotion or a low-confidence candidate.
3. For `live_ui`, the persistent repository performs insert-if-absent using stable event identity. A duplicate does not generate another notification.
4. Notification service writes one dashboard outbox item only for confidence-qualified, unclaimed, non-expired announcements. `queued` is not delivery confirmation.
5. Dashboard displays source and status explicitly; historical/simulated/static sources cannot be presented as live ODiBet observations.
6. Account credit confirmation is separate and requires an account-side Free Bets/Rewards ledger entry. No claim click or toast transitions an event to confirmed credit.

## 5. Existing application integration points

- **FastAPI:** existing `backend/app/main.py`, health APIs, Supabase token validation and role lookup are reusable. A dedicated ODiBet API/worker route is not yet wired. The current round monitor handles imported/simulated round data and must not be repurposed as a browser monitor.
- **Authentication:** production dashboard uses Supabase Auth; FastAPI verifies Supabase JWTs. `SupabaseOdiBetStore` is trusted backend-only and uses service-role privileges, so it must remain isolated to the worker and never be used from the frontend.
- **Supabase:** existing `monitoring_events` is server-only and lacks promotion-specific owner/event schema. Existing Realtime includes rounds/simulations only. The new migration adds separate RLS-protected tables but is unapplied.
- **Dashboard:** `frontend/src/components/Dashboard.tsx` uses tabs, health cards, and Supabase Realtime. A dedicated OdiBet tab has been added as a clearly labeled disconnected placeholder; it does not query or display static/simulated events as live.
- **Deployment:** current `vercel.json`, `backend/railway.json`, `backend/Procfile`, `render.yaml`, and `backend/Dockerfile` do not start Playwright. Do not set the existing round monitor flag to start an ODiBet worker.

## 6. Future 24/7 cloud worker design

After policy and session support are established:

- Create a separate Railway/Render service with its own container command and one replica. Use Playwright Chromium dependencies; do not put a persistent loop inside Vercel functions or the API request process.
- Use provider secret-management for the Supabase worker key and encryption key. Put only encrypted browser profile state on restricted persistent storage. Never put session files in Git, ordinary database rows, frontend environment variables, API responses, or logs.
- Obtain cloud session by a site-permitted owner-supervised process. If MFA/CAPTCHA/verification appears, pause, mark `reauth_required`, and request manual intervention. No challenge bypass or anti-bot workarounds.
- Run the worker under a process supervisor with restart-on-failure, bounded exponential backoff, health endpoint, heartbeat, last successful observation, browser readiness, and distinct authentication status. On browser crash, restart; on auth challenge/policy block, stop and alert rather than loop.
- Add an atomic database lease before operating more than one worker. Persist last events/outbox/status in Supabase and use event/outbox unique constraints to survive restarts.
- Test reconnects, SIGTERM/shutdown, browser crashes, stale sessions, duplicate worker attempts, idempotent event replay, and Supabase outage in staging before enabling production.
- Verify provider disk persistence, region/network behavior, terms compliance, maintenance budget, and notification destination. None of those provider/session settings is currently approved or deployed.

## 7. Permission gates and rollout

1. **Policy gate:** obtain ODiBet authorization for automated UI observation and cloud browser use. Claim automation requires separate explicit permission. Until then, do not run the helper against ODiBet or deploy a browser worker.
2. **Owner discovery gate:** on the owner's Windows machine, use a dedicated Chrome profile with CDP bound to `127.0.0.1`, manually authenticate, manually navigate, and run the helper. Do not transmit passwords/cookies. Review the redacted output locally.
3. **Live semantics gate:** verify actual message containers/types/IDs, expiry/claimed labels, Free Bets page fields and account-ledger correlation. Refine selector adapters only from evidence, not static bundle guesses.
4. **Staging gate:** apply the migration only to an authorized staging Supabase project; test RLS isolation, Realtime, idempotency, and worker health. Production migration requires explicit deployment approval.
5. **Notification gate:** choose a destination. Until a delivery adapter is configured, dashboard notifications remain queued only and no external delivery is promised.
6. **Claim gate:** remains closed. Do not build/enable claim interactions until written permission, normal UI feasibility, and credit verification are proven. Never promise a Rain will be claimed before other eligible users.

## 8. What is not operational

No Chrome session is attached, no live DOM observation has been made, no promotion has been detected from ODiBet, no notification has been delivered, no credit has been verified, the migration is unapplied, the worker is not deployed, and 24/7 operation is not active.
