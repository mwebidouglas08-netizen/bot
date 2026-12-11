# Production Deployment Verification

Updated: 2026-12-11
Repository: `mwebidouglas08-netizen/bot`
Production frontend URL: <https://bot-phi-blond.vercel.app/>
Verified production merge: `38e7cb9870607145bbb688144a8469212b90ae86` (PR #8)
Active work branch: `arena/849c16b7-bot`

This report separates production observations obtained through the connected Vercel/Supabase connectors from local tests and authenticated workflows not yet run. A healthy platform or passing local test is not evidence that authenticated import, browser Realtime or historical simulation has run.

## Status at a glance

| Area | Status | Evidence / boundary |
|---|---|---|
| Production deployment baseline | **Production verified via Vercel connector** | Deployment `dpl_6mSj7XiCuemiDVgGJrBckwXUwhv9` is `READY`/`PROMOTED`, alias assigned, Git SHA exactly `38e7cb9870607145bbb688144a8469212b90ae86`. |
| Production HTTP/API response checks | **Not verified from this sandbox** | Vercel connector confirms deployment metadata, not arbitrary HTTP responses; outbound access here does not permit direct calls to Vercel. See production limits below. |
| Import UI at production SHA | **Deployed by source SHA; browser confirmation pending** | PR #8's ready/promoted deployment is exactly the commit containing the importer UI. No authenticated browser session or direct page interaction was available to confirm the control renders. |
| Supabase health, migration baseline and empty database | **Production verified via connector** | DB/Auth/REST/Realtime report `ACTIVE_HEALTHY`; 12 migrations recorded; `rounds=0`, multiplier values=0, no source rows, `simulation_sessions=0`. |
| Deployed RLS policy definitions | **Production verified via read-only catalog query** | Fairness reads require owner UID; simulation sessions/bets select and insert policies are owner-scoped. Two-user token-level behavior remains untested. |
| Dedicated staging environment and test accounts | **Externally blocked** | Connected Supabase listing shows no branches for the active BOT project; no dedicated staging URL or test-user tokens were supplied. No production-user testing performed. |
| Import request contract and role gates | **Locally inspected** | `backend/app/api/routes/rounds.py`, `backend/app/schemas/common.py`; details below. |
| CSV/JSON import preparation | **Implemented and production-build checked locally** | Browser-side preview, per-row checks, valid-row submission and post-import dashboard refresh. |
| Local backend auth/import tests | **Locally tested** | `39 passed, 2 skipped`; skips are opt-in Supabase tests with no credentials. |
| Authenticated Supabase import, persistence and analytics | **Awaiting dedicated staging credentials and genuine history** | No credentials or genuine records supplied in this workspace. Do not create sample “history.” |
| Historical strategy simulation and saved result | **Code path and existing local tests; real-history verification blocked** | Stored source returns 409 when there are no multipliers; generated rounds are synthetic and are not a substitute. |
| Fairness | **`INSUFFICIENT_DATA` unless supported by full evidence** | The verifier explicitly returns this result for missing/insufficient inputs; a local unit test also confirms a bad seed commitment is `FAILED`, while a matching commitment alone remains `INSUFFICIENT_DATA`. Cryptographic scheme/evidence must not be inferred. |
| Frontend production build | **Locally passed** | Lockfile install, lint, TypeScript and Next.js production build passed below. Browser/device visual checks remain pending (no browser harness/binary). |
| Worker / live monitoring | **Externally blocked** | No Railway/Render access, worker deployment or authorized live source credentials. Keep import-only; no live-monitoring claim. |
| Real-money execution | **Disabled** | Must remain `REAL_MONEY_ENABLED=false`. |

## Import API contract (source inspection)

Endpoint: `POST /api/rounds/import`
Body: a JSON array of 1–5,000 `RoundCreate` objects. CSV is parsed in the browser and converted into this API shape; the API itself does not accept multipart CSV.

- `round_id`: required string, 1–128 characters, matching `^[A-Za-z0-9._:-]+$`.
- `timestamp`: optional nullable Pydantic `datetime`. ISO timestamps (including offsets), date-only values, and Pydantic-supported numeric Unix timestamps parse. Naive values are treated as UTC; aware values are converted to UTC. Future times are rejected after normalization. The UI deliberately accepts ISO date/datetime text only.
- `multiplier`: optional nullable number from 1.0 through 1,000,000. `completed` and `end` require a value; other allowed statuses may omit it.
- `status`: `bet`, `run`, `end`, `completed`, or `unknown`; defaults to `completed`.
- `source`: schema accepts `authorized_live`, `historical_import`, `simulation`, `imported`, `import`, or `unknown`, default `historical_import`. Import route ignores caller-supplied provenance and always stores the record as `historical_import`.
- `raw_payload`: optional JSON object.

Authorization depends on the detected database schema. When the `rounds.external_round_id` production schema is present, the verified Supabase account must have role `operator` or `admin`; otherwise the route returns 403. The legacy/local schema requires role `admin` (403 otherwise). Missing/invalid authentication returns 401. Do not grant roles to ordinary users to make a test pass.

Known responses: empty array 400; more than 5,000 records 413; Pydantic body/field errors 422; future timestamps and application-level invalid rows 422 (the latter includes row indexes and at most 100 detailed errors); Supabase import RPC errors are deliberately returned as a generic 422; malformed RPC result 502. On the legacy path, success returns `imported`, `created`, `duplicates`, and `source_type=historical_import`. The production RPC response is passed through as returned by Supabase. Do not assume it reports per-row rejected details unless confirmed against that deployed RPC.

The history UI accepts `.csv` and `.json`. It displays the first 100 otherwise-valid rows plus every rejected row (while validating the full file), excludes invalid rows from submission, limits files to 10 MB, shows a truthful “submitting batch” state rather than fabricated byte-level progress, reports server counts, and refreshes the dashboard after success. In-file repeated IDs are marked invalid before submission. Database duplicates remain the server/RPC's responsibility. No records or multipliers are generated by the importer.

## Authenticated test preparation

A guarded integration suite is at `backend/tests/test_authenticated_production.py`. It skips unless all four environment values are supplied: `PRODUCTION_API_BASE_URL`, `SUPABASE_ADMIN_ACCESS_TOKEN`, `SUPABASE_USER_A_ACCESS_TOKEN`, and `SUPABASE_USER_B_ACCESS_TOKEN`. It exercises admin historical import and read-back, ordinary-user import denial, fairness record owner visibility, and saved simulation session isolation (other user receives 404).

Run only against a dedicated **staging Supabase project**, not production, because the suite writes a uniquely named round, fairness check and simulation session:

```sh
cd backend
PRODUCTION_API_BASE_URL='https://<staging-api-host>' \
SUPABASE_ADMIN_ACCESS_TOKEN='<short-lived-admin-session-token>' \
SUPABASE_USER_A_ACCESS_TOKEN='<short-lived-user-a-session-token>' \
SUPABASE_USER_B_ACCESS_TOKEN='<short-lived-user-b-session-token>' \
python -m pytest -q tests/test_authenticated_production.py
```

Provision three dedicated Supabase Auth accounts in the staging project: one operator/admin and two ordinary users. Use the application's approved role-provisioning process for the admin; keep the two test users ordinary. Obtain short-lived access tokens by signing in those users through Supabase Auth. Supply secrets through the CI secret store or a local shell session, never in chat, source control, URLs, command-line arguments, test output or shared `.env` files. If staging roles cannot be assigned through the approved operator path, stop and request an authorized project owner; do not use the service-role key from tests or weaken RLS. The suite does not prove RLS in production unless run with production URLs/accounts; production execution is not authorized or reported here.

Production verification snapshot (2026-12-11, post-merge): Vercel reports deployment `dpl_6mSj7XiCuemiDVgGJrBckwXUwhv9` as `READY`/`PROMOTED`, alias assigned, and Git SHA `38e7cb9870607145bbb688144a8469212b90ae86`, matching PR #8. The deployed source commit contains the CSV/JSON importer changes. A live browser session was not available to verify the dashboard control visually. Supabase reports DB/Auth/REST/Realtime services `ACTIVE_HEALTHY`; these service checks do not verify the app's authenticated Realtime channel. Read-only DB queries show 0 rounds, 0 multipliers, no `source_type` rows and 0 simulation sessions. Supabase migration history contains all 12 migration versions in this repository through `20261211120007`. Read-only `pg_policies` inspection shows owner predicates on `fairness_records`, `simulation_sessions` and `simulation_bets`; actual cross-user JWT/RLS behavior remains untested. No branches are listed for this active Supabase project and no dedicated staging accounts/tokens are available. Production HTTP endpoint behavior, import writes, admin login, authenticated UI interactions and two-user tests remain unverified. The connector exposes deployment metadata and database queries, not a production HTTP request tool; direct calls to the Vercel host were not attempted because this sandbox's outbound network policy does not allow that destination.

## Analytics and historical strategy workflow

Analytics endpoints `/api/analytics/overview` and `/api/analytics/distribution` are computed from records in the database. The production database currently contains zero rounds and zero non-null multipliers (read-only aggregate query); average/min/max are therefore null, and there is no latest round, multiplier distribution, trend or frequency to report; do not report zero as a property of the game or a statistical conclusion. After an operator imports authentic history, verify database rows and `historical_import` provenance, then record overview totals and distribution values from the authenticated/deployed API response.

Historical simulation uses `source=stored` and the persisted non-null multipliers ordered by source timestamp. If no rounds are present, it fails with HTTP 409 and asks for real history; it does not fall back to generated observations. The simulator supports explicit strategy configuration, stake/risk limits, starting bankroll, cashout, stop conditions and deterministic arithmetic. Saved Supabase sessions are linked to authenticated users; direct session reads filter by owner and the SQL policies restrict sessions/bets. A generated simulation is reproducible with a fixed seed but is explicitly synthetic—not a historical strategy test. Do not claim historical net results, win rate, drawdown, reproducibility over imported data or persistence until run and read back against genuine stored rounds.

## Fairness and RLS

The expected result labels are distinct: `VERIFIED`, `FAILED`, and `INSUFFICIENT_DATA`. The existing test verifies missing evidence yields `INSUFFICIENT_DATA`; a commitment hash match alone is not proof of the game outcome. A `VERIFIED` assertion requires a documented authoritative algorithm plus complete seed/commitment, client-seed/nonce and outcome evidence accepted by that algorithm. Do not guess undocumented cryptography or expose revealed seed material.

A production `pg_policies` query confirmed fairness reads use `owner_id = auth.uid()`; session reads/inserts use the session owner; bet reads/inserts check the parent session owner. Rounds are shared observations, not private per-user imports. Two-user behavior under real JWTs remains not executed. The opt-in integration test checks fairness history and saved-session visibility, but it remains pending staging credentials.

## Worker deployment preparation (not deployed)

Existing files: `backend/Dockerfile`, `backend/Procfile`, `backend/railway.json`, and root `render.yaml`. Railway/Render configurations run the API process with the readiness health check. The app's `RUN_MONITOR_WORKER` setting defaults to false; only enable it on a persistent worker-capable host after an authorized source and operational plan exist. Current source mode should remain `MONITOR_SOURCE=import`; do not configure `authorized_api` without a real authorized source adapter and credentials.

Deployment operator checklist:
1. Create a persistent Railway or Render service from the repository using the included Dockerfile/config (Railway config is under `backend`; Render blueprint is at root).
2. Set `APP_ENV=production`, `DATABASE_URL` (or supported Supabase DB URL), `SUPABASE_URL`, `SUPABASE_ANON_KEY`, server-only `SUPABASE_SERVICE_ROLE_KEY` only if the backend deployment requires it, a randomly generated `SECRET_KEY` of at least 32 characters, `CORS_ORIGINS` for the deployed frontend, `MONITOR_SOURCE=import`, `RUN_MONITOR_WORKER=false` until a worker/source is approved, and `REAL_MONEY_ENABLED=false`.
3. Never add service-role credentials to Vercel/browser variables, client bundles, logs or test tokens. Limit access to host secrets.
4. Deploy, then check `/api/health/ready` and `/api/health/monitor` in host logs/health checks. Only report heartbeat/monitoring active if the deployed worker is running and emits a recent authenticated heartbeat. A successful API health check alone is not proof of a worker or data feed.
5. Add an authorized source adapter, source documentation and credentials separately before switching from import-only mode.

No worker deployment, startup heartbeat, live feed, or ongoing monitoring is verified in this workspace.

## Local validation and external blockers

Current local results after this change: `cd backend && /tmp/bot-venv/bin/python -m pytest -q` → **39 passed, 2 skipped** (the credential-gated Supabase tests skipped); frontend `npm ci`, `npm run lint`, `npx tsc --noEmit`, and `npm run build` → **passed**. `npm run audit` → **0 vulnerabilities**. The production build does not substitute for browser interaction or desktop/mobile visual verification. Migration validation: `/tmp/bot-venv/bin/python scripts/validate_migrations.py` → 12 additive migration files and RLS table coverage passed (static checks only). `git diff --check` passed.

Awaiting authorized external inputs: (1) isolated staging API and three Supabase test accounts/session tokens to execute opt-in auth/RLS tests; (2) genuine historical export and operator import session; (3) deployed import completion evidence and read-back to verify Supabase persistence, analytics, then stored-history simulation and saved-session read-back; (4) documented fairness algorithm and complete authentic evidence for any `VERIFIED` test; (5) authorized worker host and data source to verify worker startup/heartbeat; and (6) deployed authenticated browser session for Realtime/E2E. Until supplied, those results remain **not executed**, not passed.

Safety invariant: `REAL_MONEY_ENABLED=false`. No artificial historical records or random outcomes are to be used as a substitute for historical verification. Never share tokens or service-role keys in this report.
