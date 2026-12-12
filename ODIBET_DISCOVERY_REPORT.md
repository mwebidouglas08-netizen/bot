# ODiBet Aviator Rain / Free Bet — Technical Discovery Report

**Prepared:** 2026-12-11
**Branch:** `arena/849c16b7-bot`
**Purpose:** Discovery and implementation preparation only. No ODiBet account was accessed, no live page was opened, no claim was clicked, no private endpoint was called, and no production setting or database was changed.

## Executive summary

A matching compiled Aviator JavaScript artifact is present in the Git checkout, so the earlier feasibility report's statement that no bundle was available is superseded. Static inspection of that artifact exposes likely chat message and Rain/Free Bet component structures, including visible-state names and controls. **It does not establish what ODiBet actually renders in the account owner's current browser, nor does it establish that any automation is permitted.** The bundle's provenance and relationship to the current ODiBet page are unverified.

A local, read-only Playwright/CDP discovery helper is prepared at `tools/odibet-discovery/readonly_chrome_discovery.py`. It is not run against ODiBet because no supervised browser/account session was available. No live chat structure, claim control, promotion, expiry, claimed state, awarded credit, or balance has therefore been observed. The report deliberately separates static bundle evidence from live observations.

**Recommendation:** Keep any next milestone read-only and owner-supervised, and proceed only after OdiBet's terms/support or explicit written authorization confirms that UI observation is allowed. If automated observation is not permitted, do not connect a browser; pursue only a manual, user-submitted notification workflow. Do not enable unattended claims unless separately and expressly authorized and the credit-verification flow is independently validated.

## Evidence labels used here

- **Static bundle evidence:** Text/structures found in a compiled JavaScript file. Not a live browser observation, not proof the code is active on OdiBet, and not authorization to use its internal implementation.
- **Repository evidence:** Source/configuration found in this checkout.
- **Live Supabase metadata:** Read-only introspection of the connected `BOT` Supabase project's schema, RLS policies, and Realtime publication. No row data or secrets were queried.
- **Live OdiBet observation:** None in this phase.
- **Design proposal:** A safe architecture to validate after the required permission/access gates pass.

## 1. Actual observed chat structure

### Live interface: not observed

No Chrome account session or ODiBet page was supplied to this environment. This agent runs in a sandboxed Linux workspace and cannot access the owner's Windows Chrome. I checked for Chrome/Chromium processes and attempted the helper against `http://127.0.0.1:9222`; there was no local browser process and CDP refused the connection (helper exit code 2). No ODiBet page, credential, cookie, or session data was accessed. Consequently, there is no verified live DOM tree, chat selector, message container, iframe origin, timestamp format, or rendered control.

### Static bundle findings

The checkout contains a tracked root-level file named `main.7fb4073b79ec5818.split (1).js` (about 4.8 MB). It includes an Aviator/Spribe-labeled compiled application chunk and a version string `v4.2.116-hotfix-3`. This establishes that a bundle artifact exists in the repository, but the file alone does not establish its source URL, integrity, date served by OdiBet, or authorization to automate it.

The compiled code includes a chat message collection and fields/names consistent with `id`, message type, sender metadata, text/params, and a track-by identifier. It refers to `Rain` and `TicketRain` message kinds and separate rain detail objects. These are **static source-level clues**, not verified wire/API schemas or stable selectors for the ODiBet page.

The bundle also contains a custom-looking chat-only/auto-claim code segment and private internal message/service names. Its provenance is unverified. I did not execute it, copy its claim flow, invoke internal endpoints, or use it as an integration contract. It must be treated as untrusted compiled input, not as proof that OdiBet permits automation.

## 2. Rain message structure and detection design

### Static bundle evidence

- The chat model distinguishes `Rain` and `TicketRain` message types, with `rainInfo` / `ticketRainInfo` detail objects.
- Visible/source-level fields include a rain identifier, `amountPerPlayer`, a claimability flag, and sender identity fields. A visible chat row also appears to have a message identifier and ordinary message text/parameters.
- The compiled component includes claim states named `Claim`, `ClaimDisabled`, `Claimed`, `Distributed`, and `Expired`; an Angular component selector string `app-chat-message-claim`; and a CSS hint `claim-btn`.
- These values suggest what the game client may render. They do **not** prove the ODiBet outer page's live DOM, exact button label, or claim semantics.

### Proposed classifier

Keep classification separate from observed UI state, and preserve an `unknown/needs_review` outcome:

1. **Rain announcement:** Prefer a stable visible message type/ID or explicit Rain-specific component/structure. If only text is available, require an unambiguous promotional phrase and/or a related claim control; the word “rain” by itself is not sufficient because ordinary conversation can contain it.
2. **Free Bet announcement:** Require explicit “Free Bet” wording or a verified Free Bet-specific UI component/state. Do not infer this from generic “free”, “bet”, or wallet text.
3. **Ordinary chat:** Message with no verified promotion type or explicit promotion pattern. Do not persist its body; count/shape telemetry is enough for discovery.
4. **Expired:** Mark expired only from a visible explicit expired state, a trustworthy visible expiry timestamp after it has passed, or a documented OdiBet status. A local countdown expiring is only a candidate signal, not authoritative state.
5. **Already claimed/distributed:** Require explicit visible claimed/distributed state or a correlated account-side free-bet ledger entry. A disabled button alone is ambiguous.

### Duplicate and event identity rules

- Preferred identity: OdiBet-visible stable promotion/message ID, scoped by provider, game/account owner, environment, and message type. Store a unique event key and retain first/last observed times.
- Fallback: SHA-256 of a normalized, redacted promotion text + visible timestamp + promotion type + relevant amount/state. Label it `fingerprint_only`; exact repeated announcements may be indistinguishable, so do not auto-claim on this fallback alone.
- If the same stable event changes from available to expired/claimed, record a state transition against the same promotion identity rather than a second promotion.
- The prepared local tool computes a SHA-256 fingerprint of the sanitized observation, timestamp hints, visible state, and controls to suppress repeated identical log entries. This is a discovery-log dedupe key, not a durable OdiBet event ID.

## 3. Free Bet message structure and visible claim controls

### Static bundle evidence

The bundle includes a localized toast equivalent to “You've got a Free Bet!” and visible Free Bet management UI strings for active free bets and an archive. It references an active Free Bet record with fields such as remaining count, bet amount, win amount, start/end date, number of free bets, and minimum cash-out. These are clues for what the account UI may display, not a confirmed ODiBet promotion-chat template.

The compiled Rain chat component has a claim-related control/status implementation and distinguishes enabled, disabled, claimed/distributed, and expired states. The actual button visibility, wording, accessibility role, and target in the account owner's current ODiBet page are **not live-verified**. No Free Bet announcement claim button has been observed.

The bundle contains private internal claim-flow references. These are intentionally excluded from the implementation design: do not call or emulate undocumented message buses, browser internals, or private endpoints. The prepared tool only enumerates visible DOM control labels and disabled state; it never clicks.

## 4. Account credit verification discovery

### What can be said now

The compiled client has user-facing Free Bet management strings (active list and archive) and active Free Bet metadata including an amount and end date. It also includes a “Free Bet received” style notification. No real account was inspected, no ledger entry was observed, and no credited amount or expiry was verified.

### Required evidence model before implementation

- **Claim click / toast only:** `submitted_unconfirmed`, never success.
- **Successful claim:** visible claim state changes to a documented success state **and** a correlated account-side Free Bet record appears, or OdiBet provides a documented authoritative confirmation. The two sources must be correlated to the same promotion where possible.
- **Awarded amount:** capture only the amount/value explicitly shown on the Free Bet record, together with its value type/currency and remaining-use count if visible.
- **Available promotional balance:** read the Free Bets/Rewards area, not the wallet cash balance. Store/display it in a separately named promotional-credit field.
- **Expired promotional credit:** use the explicit account-side expired/archive status or visible expiry date with a subsequent account refresh. Do not infer from an old chat announcement alone.
- **Failed or unknown:** explicit UI error can be `failed`; navigation timeout, missing ledger entry, or ambiguous/contradictory state remains `unknown`/`submitted_unconfirmed`. Re-check before any retry; never blindly repeat a click.

Promotional Free Bet value must remain separate from withdrawable cash throughout storage, API schemas, analytics, and dashboard presentation. No real-money balance or bet action is part of this work.

## 5. OdiBet automation permission assessment

**Assessment: unknown / not established.** This phase did not obtain an OdiBet terms/support response, written authorization, official integration contract, or account-specific permission. The compiled game bundle and its controls are not evidence of permission. The presence of an internal auto-claim routine is especially not authorization to reuse it.

Before any browser observation, obtain confirmation from OdiBet's published terms/support or an authorized representative that supervised automated UI observation is allowed for this account/region. Treat automated claims as a separate permission request. Confirm any allowed frequency, hosting, browser, account, or session restrictions. Do not bypass MFA, CAPTCHA, identity checks, bot protection, IP/device restrictions, rate limits, or access controls.

If observation is disallowed or the permitted route is unclear, do not attach Playwright. Offer a manual observation-and-notification process instead (for example, owner-submitted promotion details/screenshots reviewed locally, without storing unrelated account data). If observation is allowed but claims are not, keep the service notification-only.

## 6. Supervised Chrome discovery preparation

The read-only helper is in `tools/odibet-discovery/readonly_chrome_discovery.py`, with setup and operating instructions in `tools/odibet-discovery/README.md` and an isolated dependency file. It uses Playwright's CDP connection to an already-open Google Chrome tab on loopback. The owner manually authenticates and navigates first.

The helper is designed to:

- inspect visible DOM on the selected tab and its visible frames;
- report generic chat/message container shape hints, counts, and ordinary-chat-shaped container counts, without saving ordinary chat bodies;
- detect visible Rain/Free Bet/status candidate text, visible timestamps, and nearby visible controls;
- record local observation timestamps, a local synthetic fingerprint, and whether a claim control was visible (always `claim_action_taken: false`);
- produce local JSON Lines records for session start/stop, chat structure, and deduplicated candidates.

It does not navigate, click, type, submit, read cookies or browser storage, access network traffic, use internal event/API names, upload logs, or store screenshots. Handles/emails and sender prefixes are redacted on a best-effort basis; any generated logs still require local review and must not be committed/shared without redaction. A local CDP endpoint grants browser-control capability to local processes, so it must remain bound to `127.0.0.1` and the dedicated Chrome profile must be protected.

**The helper was executed in the sandbox, but could not attach to Chrome; it has not been run against OdiBet.** The sandbox has no access to the owner's Windows browser, and the local CDP endpoint was closed. It remains a preparation tool, not evidence of selectors working, not an always-on monitor, and not a cloud browser. The owner can run it locally after installing its isolated dependency and launching a dedicated loopback-debug Chrome profile, manually signing in, and navigating to Aviator. Run the host-only tab listing first, then `python tools/odibet-discovery/readonly_chrome_discovery.py --page-index N --output "$env:LOCALAPPDATA\odibet-discovery.jsonl"` in PowerShell. Do this only after observation permission is confirmed; inspect and redact the local JSONL before sharing.

## 7. Existing project integration points

### Backend and authentication

- Existing FastAPI routes and lifecycle are in `backend/app/main.py`; health endpoints live under `backend/app/api/routes/health.py`.
- Production frontend sign-in uses Supabase Auth with SSR cookie refresh (`frontend/src/lib/supabase/`, `frontend/src/proxy.ts`, and the auth callback route). Backend `require_supabase_user` verifies the Supabase access token. A legacy local username/JWT auth path remains for development; production login is configured to require Supabase Auth.
- Server role comes from `profiles` under RLS, not browser-supplied metadata. Future event APIs should preserve this authorization model and never receive OdiBet credentials/session data.
- `backend/app/services/game_monitor.py` and `monitoring_events` are the closest existing monitoring/event concepts, but they monitor/import Aviator round data, not the OdiBet chat or promotions. The authorized API adapter is explicitly unimplemented.
- `backend/app/main.py` skips background workers on Vercel. On persistent hosting, the current monitor is only started when explicitly enabled (with development-specific startup behavior) and is coupled to API lifespan/SQLAlchemy sessions. Do not simply turn that worker flag on for a browser integration.
- `frontend/src/components/Dashboard.tsx` has monitor/health and Supabase Realtime patterns that can be extended with an observation-only promotion panel; it currently has no Rain/Free Bet experience.

### Supabase schema and RLS

Read-only live introspection of the connected `BOT` project found these ten public tables, all with RLS enabled:

`profiles`, `rounds`, `fairness_records`, `server_seed_commitments`, `monitoring_events`, `strategies`, `simulation_sessions`, `simulation_bets`, `risk_settings`, and `audit_logs`.

There are no promotion, claim-attempt, credit-verification, or browser-session-status tables. Existing policies include owner-scoped access for profiles, strategies, simulation records, risk settings, audit records, and fairness rows; authenticated users can read rounds and seed commitments. `monitoring_events` has no authenticated client policy and remains server-side. Supabase Realtime currently publishes `rounds` and `simulation_sessions`, not `monitoring_events` or promotions. Local SQLAlchemy models and the live Supabase schema are not identical; design against the deployed schema and migration history, not assumptions from ORM names.

Suggested future storage is additive: an owner-scoped `promotion_events` record; a separate `claim_attempts` table only if claims are authorized; `credit_verifications` only when account-side evidence exists; and a minimal `worker_status` heartbeat/state record with no secret material. Use a stable unique external ID where available and `event_id` uniqueness/idempotent writes. Add precise RLS and grants, review service-role/bypass behavior, and explicitly approve any Realtime publication. Do not store browser profiles, cookies, passwords, tokens, or raw account balances in these tables.

### Deployment

- The existing `vercel.json` routes the frontend and backend services, but Vercel serverless execution is not suitable for a persistent Chrome session. Vercel remains the dashboard/API edge, not the 24/7 browser worker.
- `backend/railway.json`, `backend/Procfile`, `render.yaml`, and `backend/Dockerfile` currently describe the API service. They do not provision a browser worker, persistent profile volume, CDP access, or account session.
- If authorized and technically permitted, deploy a **separate** long-lived worker service/container on an approved persistent host (Railway/Render or equivalent), with browser dependencies, encrypted restricted storage, health supervision, and single-worker lease. Validate provider persistent disk, egress/IP behavior, browser image, and support policy before selection. Do not add it to Vercel or change production config during discovery.

## 8. Proposed cloud browser architecture and recovery

```text
Existing Next.js dashboard (Vercel)
  └── Supabase Auth + RLS / FastAPI APIs
              ▲               ▲
              │ safe status/events │ authenticated owner-scoped reads
              └──── separate persistent worker ────┘
                     ├── Playwright Chromium, approved normal UI only
                     ├── visible DOM observer (read-only milestone)
                     ├── conservative promotion state machine
                     └── encrypted, restricted session profile (no DB/Git copy)
```

1. **Browser session manager:** one owner-authorized browser profile on a persistent host. Human sign-in/reauthentication only. Detect login, MFA, CAPTCHA, verification, or block screens and pause. No secret retrieval or automated challenge solving.
2. **Chat monitor:** visible UI observer only after selectors/frames are verified in an authorized session. Watch UI mutations or low-frequency DOM polls; capture only relevant promotion text, visible timestamps/status, and minimal evidence. No private APIs or network interception.
3. **Detection engine:** separate parsing from state transitions; attach confidence/evidence and support unknown/ambiguous states. Use stable external IDs or a clearly labeled fingerprint fallback.
4. **Claim verification:** disabled by default. If separately permitted later, treat a click as an attempt only; require account-side Free Bet evidence and no blind retries. Notification-only remains the allowed fallback.
5. **Persistence/API:** worker sends narrowly scoped, authenticated, idempotent events to FastAPI or a worker-only database function. Supabase stores sanitized promotion evidence and state, with owner scope and reviewed RLS. Dashboard displays observation health and safe events; it never receives browser credentials or profile content.
6. **Recovery:** dedicated worker supervisor restarts crashed processes with bounded exponential backoff; worker heartbeat, browser readiness, page reachability, auth state, and monitor freshness are distinct health dimensions. A stale/invalid session, access challenge, repeated selector failure, or uncertain claim outcome pauses and alerts a human instead of retrying indefinitely.
7. **No laptop dependency after deployment:** once a permitted cloud worker is validated, its persistent host runs independently of the owner's laptop. The laptop is required only for the proposed manual discovery/reauthentication step, not for cloud uptime. Continuous service cannot be guaranteed through account challenges, policy changes, or provider outages.

## 9. Security, privacy, and operational requirements

- Never put OdiBet passwords, cookies, local storage/session state, bearer tokens, or screenshots in Git, frontend bundles, Vercel public variables, FastAPI responses, logs, or ordinary Supabase rows.
- Keep session state on an access-restricted encrypted volume with server-side key management; restrict host/operator access and document manual session rotation/revocation. If secure session persistence is not approved/supported, do not proceed with cloud login.
- Do not expose Chrome CDP remotely. For local discovery bind to loopback; for a future worker keep debugging endpoints private and disabled in production.
- Minimize personal data: do not persist ordinary chat, sender IDs/usernames, unrelated account details, full-page HTML, or screenshots. Retain only redacted promotion-specific evidence and dates needed for audit.
- Separate promotional credits from cash/withdrawable balance in DB, API, dashboard, and logs.
- Use one active worker initially, a database lease/leader election before scaling, unique event keys, and transactional state transitions. Avoid duplicate event/claim handling across restarts.
- Fail closed on unknown eligibility/expiry/claim status. Do not retry claims after timeout until fresh account evidence resolves the state.
- Keep `REAL_MONEY_ENABLED=false`. Do not alter fairness, betting, or strategy behavior for this feature.
- Add security tests for RLS cross-user isolation, event idempotency, secret/log exclusion, worker lease behavior, stale heartbeat, session-expiry pause, and claim-disabled default before any deployment.

## 10. Remaining unknowns and next gates

1. Is the tracked bundle the exact file previously shared, and is it an authorized, current artifact from the OdiBet session? Provenance, served version, and integrity are not established.
2. What exact OdiBet page/frame contains chat, and what are the real rendered message containers, text formats, timestamps, and stable selectors?
3. Which current Rain/Free Bet announcements are shown to the account, what eligibility/expiry rules apply, and which control is visible for each type?
4. Does OdiBet permit automated UI observation for this account/region? Does it separately permit scripted claiming or cloud-hosted browser sessions?
5. What page is the authoritative Free Bets/Rewards ledger, and does it expose a promotion-correlatable ID, amount/value type, use count, expiry, and explicit claim/expired/failure state?
6. Is Playwright/Chrome compatible with the permitted normal login/session lifecycle? Are device/IP binding, MFA or recurring verification expected? Do not evade them.
7. Which persistent cloud host/region and encrypted volume are allowed, and what are the worker uptime/notification budget and alert destination?
8. Can this integration remain observation-only and satisfy the user's needs if claims are disallowed?

### Current verification status

- Repository inspection: completed.
- Supabase live schema/RLS/Realtime metadata inspection: completed read-only.
- Static bundle string/component inspection: completed; provenance unverified and file not executed.
- Playwright discovery helper: Python syntax compilation, JavaScript collector syntax check, and its helper unit tests passed. A temporary Playwright install was used to try the local CDP connection; Chrome was absent and the connection failed. No OdiBet browser observation was performed.
- Authorized OdiBet browser observation: **not performed**.
- Automation permission: **not established**.
- Real claim, credit verification, production migration/deployment, and production readiness: **not performed / not approved**.

**Immediate next action:** confirm OdiBet's written policy for supervised UI observation. If allowed, the account owner should run the local helper with an isolated Chrome profile and manually navigate to Aviator; return only redacted JSONL/DOM notes for design review. Keep all cloud session, schema, API, dashboard, and claim implementation gated until those findings and authorization are reviewed.
