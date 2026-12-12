# ODiBet Monitoring Architecture (Read-Only Discovery / Prep)

**Date:** 2026-12-12  
**Status:** Design/preparation only. No live OdiBet DOM observed. No claiming enabled. No unattended authenticated browser deployed.

## Goals

- Detect OdiBet Aviator Rain and Free Bet promotions from normal visible UI evidence.
- Record deduped events in Supabase.
- Notify owner on newly detected promotions.
- Run 24/7 on a persistent cloud worker (not user laptop, not Vercel).
- Keep promotional credit verification separate from withdrawable cash.

## Non-goals / blocked until gates pass

- No automated claim clicking.
- No private/undocumented OdiBet/Spribe API integration.
- No MFA/CAPTCHA/bot-evasion.
- No credential/session-token extraction.
- No real-money betting (`REAL_MONEY_ENABLED=false`).

## Components

```text
[Owner Chrome, manual login/MFA] --supervised read-only discovery--> [JSONL evidence]
                                                       |
                                                       v
[Persistent worker host: Railway/Render/VM]
  Playwright Chromium (authorized session, encrypted volume)
    -> DOM observer (read-only)
    -> promotion normalizer/classifier
    -> dedupe/idempotency
    -> notifier (webhook/log/email/telegram - configured externally)
    -> Supabase trusted writer (service role / RPC)
    -> heartbeat/session-state reporter

[Supabase Postgres/Auth/RLS/Realtime]
  promotion_events / promotion_claim_attempts / promotion_credit_verifications / worker_heartbeats

[FastAPI] read-only status endpoints (/api/odibet/status, events) + auth/RLS
[Vercel Next.js dashboard] ODiBet panel (status, latest events, notifications, errors)
```

## Detection pipeline (read-only)

1. **Observer** captures visible chat DOM mutations into structured records (`observedAt`, text, controls, selector, data attrs, URL). No clicks.
2. **Normalizer** redacts PII, extracts candidate fields (kind, amount, currency, expiry text, status text, control labels).
3. **Classifier** labels `rain`, `free_bet`, `unknown`, or `ignore` with confidence and reason. Unknown/ambiguous never reported as confirmed.
4. **Dedupe** computes stable key: prefer observed external promo ID; else normalized fingerprint (kind + normalized text + coarse time window). Unique DB constraint prevents duplicates.
5. **State machine**: `detected -> eligible|expired|unknown`; claim states disabled (`claim_started/submitted_unconfirmed/credit_confirmed` only after explicit authorization + ledger proof).
6. **Notifier** emits on new eligible/detected events; records delivery attempt/result.
7. **Persistence** stores raw sanitized evidence + normalized event + notification audit.

## Supabase (proposed additive)

- `odibet_monitor_sessions` (worker/session health; no secrets): worker_id, started_at, last_heartbeat_at, session_state, last_error_code.
- `odibet_promotion_events`: owner scope, source, kind, external_promo_id nullable, fingerprint, message_text_redacted, amount_value/text, currency, status, confidence, observed_at, expires_at, evidence_json.
- `odibet_notification_events`: promotion_event_id, channel, status, attempted_at, delivered_at, error_code.
- `odibet_credit_verifications`: promotion_event_id, verification_status, amount/currency/count, ledger_reference, observed_at, evidence_json.
- RLS: owner read; worker writes via service role/RPC; no anon/auth direct inserts. Realtime optional for safe summary table only.

## 24/7 worker

- Persistent container/VM, not Vercel. Restart policy `always/on-failure`.
- Leader lease/lock (single active claimer/observer) to avoid duplicates.
- Heartbeat every 30s; stale after 2m => alert.
- On crash/network error: bounded exponential backoff reconnect.
- On login/MFA/CAPTCHA/expired session/selector drift: set `reauth_required`, pause, notify owner; no bypass.
- Encrypted profile volume; secrets in host secret manager.

## Security

- No secrets in frontend/Git/logs/DB rows.
- Service role key server-only.
- Least-privilege DB writes.
- Redact PII/personal chat content.
- Audit all detections/notifications/state changes.

## Verification gates before live claiming

1. ODiBet written permission/policy clarity.
2. Supervised read-only discovery evidence with real DOM samples.
3. Stable selectors/identifiers confirmed.
4. Attributable credit-ledger confirmation method confirmed.
5. Idempotency/restart/reauth tests pass.
6. Owner approval for unattended cloud session.
