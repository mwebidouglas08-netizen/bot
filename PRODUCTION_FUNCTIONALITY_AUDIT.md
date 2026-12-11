# Production Functionality Audit

**Application:** Aviator Analysis Platform  
**Production URL:** https://bot-phi-blond.vercel.app/  
**Audit date:** 2026-12-11  
**Repository branch:** `arena/849c16b7-bot`  
**Production deployment inspected:** Vercel deployment `dpl_4q2hG5hRQNRjQ2VsxEW8Gp4k1Coe`, READY/PROMOTED from `main` commit `6d22743069968d12e0cf0e8da051e44865292044`.

## Scope and evidence limits

Reviewed the checked-out backend, frontend, migrations, RLS policies, deployment configuration, and CI workflow. Queried the connected Supabase project for the actual table/column definitions, row counts, applied migration history, RLS policies, and DB/Auth/REST/Realtime health. Inspected Vercel production deployment metadata and build events.

This workspace has no production browser/DevTools session and outbound web access to the production domain is not available. Therefore no claim is made that the production page, browser network requests, browser console, login flow, or live production API responses were exercised. A READY Vercel build is not treated as runtime/API verification. The feature status below distinguishes static/code evidence from production runtime evidence.

## Executive finding

The dashboard can render, but production has **no round feed and no persistent monitoring worker**. Supabase DB, Auth, REST, and Realtime report healthy, while the audited tables contain **zero rounds, fairness records, commitments, monitoring events, strategies, simulation sessions, simulation bets, and audit events** (one profile and one risk-settings row exist). With no rows and no authorized ingestion source, analytics/history have no meaningful production observations to display.

Vercel deploys only the Next.js frontend and request-scoped FastAPI service. It has no cron and no persistent worker. FastAPI intentionally skips the local monitoring loop on Vercel/production. The configured source defaults to passive `import`; `authorized_api` has no adapter and must remain blocked until an official authorized contract is provided. No private endpoint was inferred or scraped.

## Feature-by-feature findings

| Area | Status | Findings and evidence |
|---|---|---|
| Frontend shell/navigation | **Code/build verified; browser workflow unverified** | Nine sections exist in `frontend/src/components/Dashboard.tsx`. Current production deployment is READY, and the local Next production build/lint/typecheck pass. Browser console, responsive behavior, and every action were not exercised in a real browser. |
| Frontend → FastAPI routing | **Configured; production response unverified** | `vercel.json` rewrites `/api/*` to the FastAPI service and all other paths to Next.js. `frontend/src/lib/api.ts` uses same-origin relative `/api` requests by default, sets request IDs, bearer tokens, timeouts, JSON validation, and bounded GET retry. No production endpoint response was fetched in this audit. |
| Health/readiness | **Partially working** | `/api/health` performs a database ping and reports separate dependency fields; `/api/health/ready` currently requires DB connectivity and configured Auth, but Auth is configuration-based, not an app-side live Auth probe. Worker and Realtime are reported separately. The production endpoint was not called, so current live API/DB readiness remains unverified. |
| Supabase database | **Service healthy; data empty** | Supabase reports DB `ACTIVE_HEALTHY`. Actual schema uses UUID rounds and normalized names such as `external_round_id`, `crash_multiplier`, and `source_timestamp`, not legacy ORM names. Read compatibility for rounds/analytics and some list endpoints is present. Table counts are in the verification report. |
| Supabase Auth | **Service healthy; app login unverified** | Supabase Auth reports `ACTIVE_HEALTHY`. The frontend SSR proxy uses Supabase Auth; backend Supabase token validation checks Auth and the server-maintained `profiles.role`, rather than trusting browser metadata. No account login was performed. Most newly created profiles default to `user`; legacy `require_admin` routes therefore reject ordinary users. |
| RLS and ownership | **Mostly scoped; not every route uses caller RLS** | Existing project policies scope profiles, strategies, sessions, bets, risk settings, and audit reads by `auth.uid()`. Public application-table grants are restricted. Rounds and commitments are authenticated read-only; fairness and monitoring are intended server-only. The existing SQLAlchemy API DB connection does not automatically inherit a browser JWT, so routes must either pass the caller JWT through PostgREST or explicitly enforce ownership. New simulator writes use a caller-JWT RPC and owner RLS; risk preferences use caller-JWT PostgREST. Other legacy SQL routes still require migration/review. |
| Round history and imports | **Reads compatible; operator-only historical import implemented, not exercised with a real operator account** | `/api/rounds` maps the Supabase schema. The branch adds an authenticated CSV upload UI and an operator/admin-only caller-JWT RPC path. The database function rechecks the profile role, caps requests at 5,000, validates values, deduplicates on external round ID, records `historical_import` provenance and an audit event, and cannot accept a caller-selected live source. The migration is applied remotely and its security-definer/empty-search-path configuration and function grants were inspected. A synthetic/test call verifies backend payload construction only; no production user import was performed because no authorized historical dataset/account session was supplied. Delete remains admin/local-legacy-only and is not a supported Supabase operation. |
| Monitoring | **Not operational in production** | `MONITOR_SOURCE` defaults to `import`; that is passive waiting, not a live connection. The monitor loop runs only in a persistent local process; Vercel lifespan skips it. The authorized API branch is an explicit placeholder. The Vercel project has no worker service or cron. Supabase has no monitoring events and no rounds. The dashboard's process-local WebSocket is not a production backplane. |
| Realtime | **Supabase service healthy; app subscriptions partially implemented/unverified** | Supabase Realtime reports DB and replication connected. The dashboard subscribes to `rounds` and `simulation_sessions` and cleans up the channel, but it does not subscribe to monitoring events, fairness results, or risk alerts. The local FastAPI WebSocket is in-process, anonymous, and not routed as a persistent production socket; `NEXT_PUBLIC_WS_URL` is unset in the frontend code by default. No browser subscription was tested. |
| Fairness | **Fail-closed and Supabase-persisted; no production evidence to verify** | `fairness_verifier.py` only reports a proven commitment hash match; crash-outcome verification remains `INSUFFICIENT_DATA` without authoritative algorithm inputs. Fairness checks persist through the owner-authenticated `record_fairness_check` RPC, which rejects caller claims of `VERIFIED`; history and commitment reads forward the caller JWT and select only safe columns (never `server_seed`). The production schema grants SELECT only on safe fairness fields and has owner-scoped RLS. Tests cover the RPC payload and exclude the revealed seed. No authenticated production check or two-user isolation test was run. |
| Strategy simulator | **Calculation works locally; production history/persistence was broken; branch fix added** | Existing engine was float-based. The stored-source path silently fell back to generated data when history was empty, and simulator persistence/list/detail used legacy ORM/global reads. This turn changes stored-source behavior to return a clear conflict if there are no stored multipliers, moves money calculations to `Decimal`, loads limits per user, persists session/bets/audit via an atomic `save_simulation` RPC under the caller JWT, and owner-filters session reads. The additive RPC/RLS migration was applied and verified in Supabase. The branch code still needs deployment and a real signed-in runtime exercise. |
| Risk management/settings | **Previously process-local/global; branch fix added, runtime not verified** | The prior settings route stored overrides only in process memory and required the legacy admin role, so it did not provide durable per-user preferences. This turn moves Supabase preferences to the existing `risk_settings` row via JWT-scoped PostgREST, bounds changes by deployment ceilings, writes an owner-scoped audit row, and keeps monitoring source deployment-managed. Simulation reads the caller's stored limits. No cross-user browser/RLS test or production API exercise has yet been run. |
| Analytics | **Queries read real tables; no data to analyze** | Overview/distribution use schema-aware queries. Current production round/simulation/fairness/event tables are empty, so meaningful charts and statistics cannot exist until records arrive. Date filters/pagination exist for round history, but analytics overview/distribution are bounded recent samples, not a complete date-filtered analytics suite. |
| Settings and system logs | **Partially functional** | Settings reads/updates were formerly global/in-memory and the log view is backed by recent monitoring events. The branch now saves per-user risk controls, but monitor source is explicitly read-only/deployment-managed. Existing system event/history write paths still include legacy-model operations. |
| Deployment | **Branch preview READY; production still on earlier commit; worker absent** | Production deployment `dpl_4q2hG5hRQNRjQ2VsxEW8Gp4k1Coe` is READY/PROMOTED for PR #5 merge commit `6d22743069968d12e0cf0e8da051e44865292044`. PR #6 implementation commit `fcfccadcfa4a7a56aad3f3a33f3e965716e1034c` and later documentation commit `7c40ca5f31ab6fceb40d0c4573cfa7b2db687b64` both have Vercel preview deployments READY; latest checked preview is `dpl_3pmoMvHDGvsaKUsdq17rQ77kkDuT`. GitHub backend/Docker/frontend checks and Vercel Preview passed. Preview metadata does not establish authenticated endpoint or browser behavior; production has not been promoted. Vercel contains only backend/frontend services and no cron/worker. |

## Confirmed live Supabase table counts

Queried via `count(*)` against the connected production project on 2026-12-11:

| Table | Rows |
|---|---:|
| `profiles` | 1 |
| `rounds` | 0 |
| `fairness_records` | 0 |
| `server_seed_commitments` | 0 |
| `monitoring_events` | 0 |
| `strategies` | 0 |
| `simulation_sessions` | 0 |
| `simulation_bets` | 0 |
| `risk_settings` | 1 |
| `audit_logs` | 0 |

## Corrective changes made in this branch

1. Stored-history simulation no longer silently substitutes synthetic rounds when history is empty; it responds with a clear `409` and instructions to import/ingest history or explicitly choose generated simulation.
2. Monetary bankroll, stake, payout, profit, exposure, and drawdown calculations now use `Decimal` internally with cent rounding. Round-count reporting counts examined rounds rather than the maximum configured cap.
3. Saved simulations are persisted through a caller-JWT Postgres RPC. It atomically writes the session, per-round bet results, the user's strategy configuration, and an audit row. Session list/detail queries filter by the authenticated owner.
4. The simulator uses authenticated per-user Supabase risk settings. The Settings screen now persists risk preferences through RLS, and monitor source is visibly deployment-managed rather than falsely presented as a working user-toggle.
5. Added migration files matching the applied Supabase migration versions. The first adds simulation result fields plus owner-scoped insert grants/policies and `save_simulation`; the second upserts the user's strategy config in the same transaction. Both were applied to the connected Supabase project and their columns/policies/function were queried afterward.
6. Added owner-scoped fairness persistence/history and safe-column commitment reads, with the applied `record_fairness_check` RPC rejecting `VERIFIED` input. The owner-read policy and safe-column grants were checked in the Supabase catalog; `server_seed` is not granted to authenticated clients.
7. Added a CSV historical-import workflow, server-side size/value validation, and an operator-only idempotent RPC. The applied remote migration uses `SECURITY DEFINER` with an empty `search_path`; catalog checks confirmed authenticated EXECUTE and no anon EXECUTE. Production still has zero rounds/events; no import was executed.
8. Added regression coverage for empty stored history, Decimal arithmetic, caller-JWT RPC payloads, risk-setting behavior, Supabase-schema reads, and historical import role/provenance checks. The backend suite passes 37 tests; frontend lint/typecheck/build passes.

## Remaining blockers

- **Live ingestion:** no official authorized provider contract, API/webhook/stream specification, or source credentials are present. A real adapter cannot be implemented safely without the provider's documented interface and authorization. No worker host is connected/configured; Vercel is not hosting one.
- **Historical imports:** the operator-only path is implemented and the RPC migration is applied, but no trusted historical dataset or production operator session was available for a real import. Supabase-schema round deletion remains unsupported.
- **Fairness:** owner-scoped write/history and safe commitment reads are implemented, but no real production user check or multi-user RLS isolation exercise was run; crash-outcome verification correctly remains insufficient without authoritative evidence.
- **Broader Supabase migration:** settings, simulator, fairness, and historical import have caller-RLS paths. Strategies CRUD and remaining audit/event/system-log writes still need route-by-route ownership/schema review; do not assume every API action is now production-compatible.
- **End-to-end evidence:** no signed-in production API request, browser network/console inspection, multi-user RLS test, realtime browser subscription test, or persistent worker recovery test has been possible in this workspace.
- **Production rollout:** the current branch changes require CI, a Vercel preview, runtime tests, and an approved production promotion after remaining migration work.
