# Architecture and Current Deployment Boundaries

## Intended system

```text
Browser (Next.js)
  ├─ same-origin /api/* calls → FastAPI service
  ├─ Supabase Auth session (public client key only; RLS enforced)
  └─ Supabase Realtime subscription (only for published, policy-safe rows)

FastAPI service (server only)
  ├─ verifies user identity and role
  ├─ reads/writes normalized Supabase/Postgres application schema
  ├─ enforces per-user risk/simulation limits and audit trail
  └─ reports truthful health/readiness and source provenance

Persistent worker (separate process/host)
  ├─ consumes only an authorized documented source or explicit historical import
  ├─ validates/deduplicates and persists with idempotency
  └─ emits durable heartbeat, source age and errors
```

This is the desired target, not the verified current production architecture.

## Current implementation (observed in repository)

- Vercel root configuration defines separate `backend` FastAPI/Python and `frontend` Next.js services, with `/api/*` rewrites to backend and other paths to frontend.
- Frontend wrapper in `frontend/src/lib/api.ts` calls same-origin `/api/*`, but still reads an application bearer token from `localStorage`.
- A Supabase Auth frontend path and backend Supabase token verifier exist, but most existing API handlers retain legacy username/password JWT auth or no user identity; this is a split architecture.
- Backend SQLAlchemy models and API handlers are legacy/SQLite-shaped; the hosted BOT schema is normalized and UUID-based. Do not point these ORM paths at BOT and assume compatibility.
- `backend/app/database.py` builds SQLAlchemy engine at import. Vercel SQLite protection in `backend/app/config.py` rejects the default SQLite URL. The project environment inventory was empty when inspected; production backend health failed.
- Vercel lifespan deliberately skips `create_all`, default admin bootstrap, monitor loop and WebSocket publisher. Request-scoped functions are not a persistent worker.
- Monitor supports synthetic rounds for `simulated`, passive `import`, and placeholder `authorized_api`; no authorized operator adapter is present.
- The local WebSocket manager and publisher are in-process and unauthed; not suitable for multi-instance production.
- Local app health route returns static API status; it does not prove a database connection. Supabase Edge health checks a round query, but was not invoked during audit.

## Data and trust boundaries

- Supabase BOT project is `lxczixbtysnqklocrqjk` in `eu-west-1`. Existing data tables use UUID keys and owner references; inspect migrations/catalog before changes.
- Public browser config may include Supabase URL and publishable/anon key only. Service-role keys, DB URLs, signing secrets and operator credentials must be server-only.
- RLS is enabled on all ten public app tables, but policies and grants need behavior tests under anon and distinct users. RLS enabled is not evidence of correct isolation.
- Real-money execution is disabled. It must stay disabled absent separate documented, authorized, validated official operator integration.
- A seed commitment check proves commitment equality only; crash outcome verification requires official algorithm evidence and independent vectors.

## Target persistence responsibilities

- `rounds`: imported/authorized observations only, source + timestamp + deduplication identity.
- `server_seed_commitments` / `fairness_records`: public commitments and evidence metadata; protect revealed seeds and private proof inputs.
- `profiles`, `risk_settings`, `strategies`, `simulation_sessions`, `simulation_bets`, `audit_logs`, `monitoring_events`: owner scoped and accessed through policies or trusted backend roles.
- Use transactions for session/bet/risk updates and idempotency for ingest; preserve audit provenance and dataset/config snapshots for repeatable simulation.

The exact ownership map and API-to-schema mappings remain a remediation gate. Do not make schema changes until the table-by-table mapping is approved.

## Required runtime health model

Expose separate liveness and readiness. Liveness answers whether the process can serve; readiness performs bounded checks for required persistence and core dependencies. Include structured dependency states, timestamp, source mode and stale age. Health must not say `ok` when DB queries fail, Realtime is disconnected, worker heartbeat is stale, or no authorized source exists. Avoid returning secrets, raw exception strings, or credentials.

## Reference files

- Production findings: [`../PRODUCTION_AUDIT.md`](../PRODUCTION_AUDIT.md)
- Remediation gates: [`../PRODUCTION_REMEDIATION_PLAN.md`](../PRODUCTION_REMEDIATION_PLAN.md)
- Feature statuses: [`../FEATURE_IMPLEMENTATION_MATRIX.md`](../FEATURE_IMPLEMENTATION_MATRIX.md)
- Security: [`../SECURITY_AUDIT.md`](../SECURITY_AUDIT.md)
- Environment map: [`../PRODUCTION_ENVIRONMENT_REFERENCE.md`](../PRODUCTION_ENVIRONMENT_REFERENCE.md)
