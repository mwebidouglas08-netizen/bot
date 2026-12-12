# ODiBet Aviator Rain / Free Bet Monitoring — Architecture & Feasibility

**Prepared:** 2026-12-11  
**Scope:** Initial discovery and architecture only. At the time of this initial report, no ODiBet account or live site had been accessed and no Aviator bundle had been inspected. A follow-up found a tracked compiled Aviator JavaScript artifact and prepared a supervised read-only DOM discovery tool; see `ODIBET_DISCOVERY_REPORT.md` for the updated findings. No credentials were requested, and no production configuration was changed.

## Executive assessment

A separate, persistent cloud process is a technically plausible place to run an authorized browser monitor while the owner's Windows laptop is off. The existing repository already has a Next.js dashboard, a FastAPI backend, Supabase persistence, Realtime subscriptions, and Railway/Render deployment scaffolding.

**Automatic ODiBet promotion claiming is not yet feasible to approve or implement.** A tracked compiled Aviator JavaScript artifact has since been located; its provenance and relationship to ODiBet's live page are unverified, and it does not establish live selectors, a supported claim API, account access, or permission for scripted monitoring/claiming. The repository's `authorized_api` monitor branch explicitly says there is no documented adapter and does not connect. The worker is disabled by default and the Vercel lifespan intentionally does not run it. See `ODIBET_DISCOVERY_REPORT.md` for the follow-up findings.

The first safe milestone is **authorized, read-only observation** of the normal user-facing chat UI, if ODiBet explicitly permits it. Claim automation should be considered only after ODiBet's rules and an authorized test process have been confirmed. There must be no CAPTCHA/MFA bypass, anti-bot evasion, private endpoint guessing, or automatic retry when claim outcome is uncertain.

## Repository findings

| Existing component | Finding |
|---|---|
| Frontend | Next.js dashboard in `frontend/src/components/Dashboard.tsx`; Supabase Auth sign-in exists at `/login`. The dashboard subscribes to `rounds` and `simulation_sessions`, polls core views, and reconnects its legacy websocket. There is no Rain/Free Bet section. |
| FastAPI | API routes, health reporting and Supabase authentication already exist. Import authorization uses the server-maintained profile role; user/browser metadata is not trusted. |
| Monitor | `backend/app/services/game_monitor.py` supports `simulated`, passive `import`, and an intentionally unimplemented `authorized_api` placeholder. It does not monitor a browser or ODiBet. |
| Process lifecycle | `backend/app/main.py` skips background tasks on Vercel. On a persistent host the monitor starts only when `RUN_MONITOR_WORKER=true`; that default is false. The present monitor is coupled to the API lifespan and ORM session, so a dedicated worker should be split/refactored rather than simply enabling this setting. |
| Deployment scaffolding | `backend/railway.json`, `backend/Procfile`, and `render.yaml` run the API. They are not an ODiBet browser-worker deployment and do not configure an ODiBet account session. |
| Supabase | Existing normalized schema includes profiles, rounds, monitoring events, fairness, strategy/simulation, risk, and audit data. RLS policies exist for private records. There are no promotion, claim, credit-verification, browser-session metadata, or worker-heartbeat tables. |
| Existing worker helper | `backend/app/services/supabase_worker_store.py` uses a trusted service client. Any worker secret must remain server-side; prefer narrowly scoped writes/RPCs or a dedicated least-privilege database role instead of broad service-role use. |
| Aviator/OdiBet artifacts | A tracked compiled Aviator bundle is present at the repository root and contains static Rain/Free Bet UI clues. Its provenance is unverified; no ODiBet live DOM, stable selectors, account claim flow, or approved API contract has been verified. Aviator fairness code is not a promotion integration. |

## Proposed architecture (conditional on permission)

```text
Vercel Next.js dashboard
        │ Supabase Auth + RLS / Realtime
        ▼
Supabase ───── FastAPI API (existing; admin/operator APIs)
   ▲                         ▲
   │ narrowly scoped writes │ health/config APIs
   └──── persistent worker ─┘
          ├─ Playwright Chromium, normal ODiBet UI only
          ├─ monitor/detector (read-only first)
          ├─ claim state machine (disabled until authorized)
          └─ encrypted persistent profile on restricted volume
```

1. **Keep Vercel for the dashboard.** Do not run a persistent Chromium session in Vercel functions.
2. **Add a distinct persistent worker service** using the backend image or a dedicated worker image on Railway/Render (or an equivalent VM/container host). Run one active browser/claim worker initially. Use a database lease/leader lock and idempotency constraints before increasing replicas.
3. **Use Playwright against the ordinary authorized page UI.** Prefer accessible DOM roles/text and stable documented selectors. Use a read-only DOM observer for the initial milestone. Do not inspect or call undocumented internal endpoints, hook private JavaScript APIs, tamper with signatures, or evade site controls. If the UI is inaccessible to supported automation, stop and request an official integration path.
4. **Keep session material out of Git, Vercel client variables, logs, and ordinary Supabase rows.** Store encrypted Playwright state/profile on an access-restricted persistent volume; use a cloud secret manager/KMS for encryption keys. Never expose cookies, local storage tokens, passwords, or screenshots containing account data to the dashboard. Restrict remote browser access to an authorized operator.
5. **Treat session renewal as human-in-the-loop.** Detect a login page, expired-session message, MFA challenge, CAPTCHA, or verification requirement; halt claims and alert the owner. Provide a secure manual reauthentication workflow. Do not automate or bypass MFA/CAPTCHA, and do not promise uninterrupted claims across session expiry.
6. **Send normalized events to FastAPI/Supabase.** The worker records observation/claim state through narrowly scoped authenticated service writes or RPCs. The dashboard reads owner-scoped records and subscribes to safe promotion/claim tables; secrets and browser state are never published over Realtime.

### Detection and deduplication

- Extract message content and visible state from the authorized chat DOM only after actual page inspection identifies stable accessible elements.
- Prefer an ODiBet-provided promotion/event identifier. If none is exposed in the UI, a normalized fingerprint can prevent obvious repeats, but identical-looking messages may be ambiguous; those must be marked for review, not silently treated as unique claims.
- Record classification confidence and evidence (message text, visible timestamp, promotion identifier, observed claim-button state) without storing excess personal/account data.
- Use explicit UI states for available, expired, already claimed, unknown, and unavailable. A timer or text alone is not proof that a promotion remains claimable.

### Claim and credit verification state machine

A claim button click is **not** success. Proposed states:

`detected → eligible_pending_review → attempt_started → outcome_unknown | failed | submitted_unconfirmed → credit_confirmed`

Only transition to `credit_confirmed` when an authoritative account-facing Free Bets/Rewards entry is observed (or ODiBet supplies a documented confirmation). Record credited amount, currency/value type, expiry, and timestamps only when visible and attributable to the specific promotion. Keep promotional credit separate from cash balance. For timeouts or navigation errors, first re-check claim state and credit ledger; never blindly click again. The UI should display `unknown/unconfirmed` separately from success.

**Recommended rollout:** begin in observation-only mode, then add operator-confirmed claims if authorized, then consider automatic claims only with explicit written permission and a verified idempotent/confirmation process. If OdiBet disallows automation, stop at observation or do not connect at all.

## Supabase data model proposal (additive migration only)

Inspect the deployed schema again immediately before migration; the following is conceptual, not SQL applied to production.

- `monitoring_workers`: worker identifier, version, lifecycle state, last heartbeat, last error category, started/stopped timestamps. No credentials/session blobs.
- `promotion_events`: owner/account scope, source (`odibet_ui`), visible promotion ID if available, type (`rain`/`free_bet`/`unknown`), sanitized display text/evidence metadata, observed/expiry timestamps, normalized fingerprint, detection confidence, status. Unique constraint for source + owner + stable external ID (or carefully defined fingerprint).
- `claim_attempts`: promotion FK, attempt idempotency key, start/end timestamps, result (`started`, `failed`, `unknown`, `submitted_unconfirmed`, `credit_confirmed`), safe UI evidence metadata, error category. Enforce one unresolved attempt per promotion and make retries conditional on a fresh verification.
- `credit_verifications`: promotion/attempt FK, observed Free Bet entry identifier if the UI exposes one, amount/value type, status, observed timestamp, expiry, and sanitized proof metadata. No cash balance snapshots unless required and expressly approved.
- `account_session_status`: owner, state (`valid`, `expired`, `reauth_required`, `blocked`, `unknown`), checked time, expiry estimate if explicitly shown, and error category. **No password, cookie, local storage, or bearer token.**

RLS should make promotion/claim/credit/session-status records visible only to the owning account and authorized administrators. Worker writes should use server-side credentials/RPCs with minimal permissions. Heartbeat access should be separately restricted. Do not publish sensitive session or claim evidence through broad Realtime subscriptions.

## 24/7 operations plan

- Deploy one persistent container/VM with Playwright browser dependencies, controlled egress, encrypted persistent storage, process supervision, automatic restart, and a stable region/IP only if OdiBet permits it.
- Separate liveness from readiness: process alive, browser connected, authenticated session valid, and monitor active are distinct states.
- Write a heartbeat at a bounded interval (for example, every 30 seconds); alert when stale (for example, over 2 minutes). Persist restart count, last successful page check, and session state. Use external uptime monitoring as well as the dashboard.
- On browser crash, restart with bounded exponential backoff and reconnect to the persisted profile. On auth challenge, policy block, repeated selector failure, or uncertain claim outcome, pause automation and request human review rather than looping.
- Avoid multiple workers claiming simultaneously. Use a lease/leader lock, unique event keys, and a transactional claim-attempt state change.
- Baseline sizing for one Playwright Chromium worker should start around 2 vCPU, 2–4 GB RAM, and encrypted persistent disk sized from measured profile/log needs. Validate resource use under permitted test load before selecting a plan. Exact 24/7 cost depends on provider, region, persistent storage, egress, monitoring, and Supabase plan; no current price quote is asserted here.

## Test plan

1. Unit-test parser/classifier against manually created **non-production** HTML fixtures and edge cases (duplicate messages, edited messages, expiry, localization, missing controls). Label fixtures as fixtures; never present them as ODiBet evidence.
2. Run authorized read-only observation against a designated test account or environment. Verify actual DOM structure and session behavior with the account owner present; redact account identifiers in artifacts.
3. Test dedupe/idempotency, unknown-outcome handling, worker lease, restarts, stale-heartbeat alerts, and database RLS in isolated staging.
4. Only with written OdiBet permission, test a claim using an explicitly authorized promotion/account. Compare the resulting Free Bets entry against the claim record and independently verify amount/type/expiry.
5. Test session expiry and manual reauthentication without bypassing MFA/CAPTCHA. Verify the worker remains paused until a human restores an authorized session.
6. Test dashboard Realtime as a signed-in owner and as a second user; ensure no cross-user claim, promotion, or session leakage.
7. Do not declare production readiness until successful authorized observation, claim, award verification, restart/session recovery, and security tests have real evidence.

## Feasibility and authorization gates

| Capability | Current assessment | Required evidence before implementation |
|---|---|---|
| Persistent 24/7 cloud process | **Technically feasible** | Owner-approved host, secret manager, persistent encrypted volume, budget, and worker health/alert policy. Existing scaffolding runs the API, not this browser worker. |
| Authorized ODiBet login in cloud browser | **Unknown / blocked** | ODiBet terms and written authorization for cloud browser use; account owner-provided manual sign-in and permitted reauthentication process. Confirm whether device/IP binding is expected, without evasion. |
| Aviator chat message detection | **Unknown / not live-inspected** | Authorized test access, a supervised accessible-DOM inspection session, and confirmation observation is allowed. Static bundle clues are documented in `ODIBET_DISCOVERY_REPORT.md` but do not verify live DOM/selectors. |
| Rain/Free Bet eligibility and expiry | **Unknown** | Actual user-visible message/action semantics and official rules. Do not infer from private scripts or guessed selectors. |
| Claim action | **Not approved / unsupported by current repo** | Written OdiBet permission or documented official API/automation policy, a permitted test promotion, and a supported user-facing claim procedure. |
| Award verification | **Unknown** | Authoritative visible Free Bets/Rewards ledger and a reliable way to correlate the awarded credit to the promotion. |
| 24/7 continuity | **Conditional, not guaranteed** | Persistent host and supervision are necessary but not sufficient; session expiry, MFA, CAPTCHA, site changes, eligibility, and provider outages can stop monitoring. Human reauthentication remains required when challenged. |
| Compiled Aviator JavaScript bundle | **Located locally; static strings/components inspected** | Verify provenance, served version, integrity, and relevance through an authorized observation. Do not treat a compiled game bundle as an authorized claim API. |

**Permissions/info needed from the account owner before implementation proceeds:**

1. Written confirmation from OdiBet (or its published terms/support) that automated UI observation and, separately, scripted promotion claiming are allowed for this account. Clarify any automation limits and approved browser/API integration.
2. An owner-controlled staging/test account or explicitly authorized test session. Do not send passwords, MFA codes, cookies, or service-role keys in chat. Supply access through a secure temporary method selected by the project owner.
3. Permission for a human-supervised read-only browser inspection of the actual OdiBet Aviator page. A local compiled bundle is present, but its provenance and correspondence to the current OdiBet page are unverified; no live page was accessed.
4. Documentation or a supervised example of the official Free Bets/Rewards ledger evidence used to verify awarded credits, plus the intended account/region rules.
5. Approval of a persistent cloud provider/region, encrypted storage, monitoring/alert destination, and a 24/7 operating budget.

## Recommendation

Proceed only with a discovery gate, not claiming implementation: obtain OdiBet's automation permission and an authorized non-production observation session, then validate the normal UI read-only. In parallel, design an isolated persistent worker, migrations, and dashboard views without enabling live browser access. Keep claim automation disabled until the authorization and award-verification gates pass. If OdiBet forbids automation or requires anti-bot/MFA bypass, do not implement that portion.

**Safety:** do not enable betting or real-money actions; do not scrape or guess private endpoints; do not bypass access controls; do not put credentials or browser session state in frontend code, Git, logs, or ordinary database rows. `REAL_MONEY_ENABLED` remains false.
