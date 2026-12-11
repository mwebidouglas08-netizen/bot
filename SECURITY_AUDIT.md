# Security Audit

**Date:** 2026-12-11
**Method:** source/config/catalog review. No penetration test, authenticated RLS behavior test, credential rotation test, or production API test has been executed. Findings below are not a certification.

## High priority

### SEC-01 — Conflicting authentication systems and weak route coverage (High)
- **Evidence:** `frontend/src/lib/api.ts` stores a token in `localStorage`; login route in `backend/app/api/routes/auth.py` issues the app's JWT; separate Supabase Auth flow exists in frontend and `backend/app/security/supabase_auth.py`. Reviewed rounds, analytics, and fairness read routes do not consistently depend on Supabase user identity; mutations use legacy admin guard.
- **Risk:** bearer-token theft via XSS, inconsistent identity and route-level access enforcement; Supabase users may not be authorized by application API.
- **Action:** converge on Supabase Auth; verify access token server-side; protect every sensitive route; least privilege; remove localStorage credentials in favor of secure same-site cookies where architecture permits.
- **Test:** anonymous, expired, invalid, user A/B, admin and CSRF test matrix.

### SEC-02 — Fairness commitment listing may disclose revealed seeds (High)
- **Evidence:** reviewed `backend/app/api/routes/fairness.py` commitment listing returns server seed material; route authorization was not present in reviewed handler. Edge Function is safer by requiring auth and checking only commitment equality.
- **Risk:** disclose sensitive inputs, mislead users into believing outcome verification is proven, and make later verification/replay semantics unsafe.
- **Action:** remove seed field from list responses; return only public commitment and evidence references; seed reveal endpoint must be explicitly authorized/owned and audited. Commitment match must remain distinct from outcome verification.
- **Test:** unauthorized list cannot obtain seed; API schema contract excludes secret; independent official vectors required for any outcome status.

### SEC-03 — Production persistence/startup not configured (High availability/security)
- **Evidence:** Vercel `bot` project environment inventory is empty. `backend/app/config.py` defaults to SQLite and rejects SQLite under `VERCEL=1`; database engine initializes at import. Hosted BOT schema differs from local ORM.
- **Risk:** opaque 500; unsafe pressure to add arbitrary DB credential; eventual use of mismatched schema can expose/corrupt data.
- **Action:** fail closed/degraded, no ephemeral fallback; map to reviewed persistent schema; server-only credential; backup and staging gates.
- **Test:** no-config mode, valid DB mode, pool/permissions, read/write and restore.

## Medium priority

### SEC-04 — Process-local rate limiter (Medium)
`backend/app/security/rate_limit.py` keeps counters in memory per process. Vercel instance scaling/restarts bypass limits. Use a shared limiter or platform limits and test burst behavior across workers.

### SEC-05 — RLS policy behavior untested (Medium/High)
All ten hosted app tables have RLS enabled, but not FORCE RLS. Catalog review found nine policies; behavior and grants were not tested under anon/user A/user B/service contexts. Run policy matrix; ensure service credentials never enter browser. Review seed commitments and public round visibility against data sensitivity.

### SEC-06 — Settings are process-local; auth guard must be trusted (Medium)
`backend/app/api/routes/settings.py` uses in-memory overrides; legacy admin paths rely on app JWT. Durable settings and roles must be server-authenticated and user/admin scoped. Avoid persisting secrets in settings rows or audit logs.

### SEC-07 — WebSocket anonymous/in-memory (Medium)
Backend `ConnectionManager` accepts WebSocket connections without authenticated owner scope; event publisher is in-process. Do not enable publicly until authenticated and backed by persistent transport. Realtime must also satisfy RLS and functioning replication.

### SEC-08 — Exception suppression and observability gaps (Medium)
Publisher catches broad exceptions and drops them. Add structured, redacted error reporting and alerting; do not log authorization headers, passwords, JWTs, Supabase service keys, seed preimages, or user secrets.

### SEC-09 — Frontend request handling (Medium)
`frontend/src/lib/api.ts` sends JSON content-type for all requests, does not set timeout/retry policy or parse response schema; dashboard combines fetches and can fail as one unit. Improve error surfaces and prevent token exposure; retry only safe idempotent reads.

### SEC-10 — Security headers/CORS review incomplete (Medium)
Backend CORS defaults to localhost; Next security headers are not established by inspected config. Confirm same-origin deployment behavior; set strict CSP, HSTS, frame, referrer and content-type protections; cookie CSRF controls if cookies are introduced.

### SEC-11 — Weak/default dev credentials and production validation (Medium)
Source contains development defaults for secret/admin credentials. Production secret length is checked, but ensure every credential is unique and required configuration validated at deployment. Run Git-history and secret scanning; rotate if any real secret was committed. No secret value was retrieved from Vercel.

## Hosted security observations (catalog-only)

- Supabase target is BOT `lxczixbtysnqklocrqjk` in `eu-west-1`.
- RLS is enabled on all ten public application tables; `FORCE ROW LEVEL SECURITY` is false on all ten.
- Nine policy definitions were inventoried; exact policy execution was not tested.
- `verify-fairness` Edge Function has JWT verification enabled; `health` has JWT verification disabled. Health is read-only based on reviewed local source.
- Auth signup/email enabled, email confirmation not auto-confirmed; password minimum is six characters, no SMTP host configured. Strengthen minimum according to product policy and configure mail before production onboarding.
- Production Auth site URL now reads `https://bot-phi-blond.vercel.app` with localhost callback allowlist. Configuration is not a test of email delivery or callback.
- `real_money_enabled` defaults false and no authorized operator integration was identified. Maintain disabled state.

## Verification still required

1. Full dependency/SCA audit, frontend and Python; pin runtimes and remediate vulnerable dependencies.
2. Secret scan of full repository history and rotation plan.
3. Endpoint inventory with auth, owner scope, method, rate, and data classification.
4. Test RLS and SQL grants against authenticated users and anon, including cross-user access.
5. CSRF/XSS/CSP/cookie, CORS, upload/input validation, request-size and abuse tests.
6. Deployed penetration test, alerting, backup/restore and incident response runbook.

**Disposition:** production security acceptance is **NOT VERIFIED**. Fix SEC-01 through SEC-03 before enabling user-facing persistence; keep real-money execution disabled.
