# Aviator Analysis Platform

An existing FastAPI + Next.js application for historical round analysis, fairness evidence review, strategy simulation and risk controls. This repository is being remediated in place; it is not a replacement implementation.

> **Production status: NOT READY.** The Vercel production alias returned HTTP 500 in an audit on 2026-12-11. Vercel project metadata reports a ready deployment, but the project environment inventory is empty and API health could not be fetched. Supabase project BOT (`lxczixbtysnqklocrqjk`, `eu-west-1`) is active, but the hosted schema does not match the legacy ORM, its app tables were empty at inspection, and Realtime DB/replication connectivity was false. See the audit artifacts below.

## Safety and capability limits

- No future crash prediction or guaranteed profit claims.
- Historical results and simulation do not prove predictive advantage or future profit.
- A SHA-256 seed commitment match proves only commitment equality, not that the crash outcome is correct.
- No official Aviator algorithm specification and independent vectors have been obtained; outcome verification remains `INSUFFICIENT_DATA` where evidence is incomplete.
- No authorized live data source/operator integration is available. Synthetic data must remain clearly labeled as simulation.
- Real-money execution must remain disabled. No undocumented operator API or betting endpoint is used.

## Current status and evidence

Production readiness is **not verified**. The production frontend returned HTTP 500. The missing Vercel `DATABASE_URL` predicts backend/API startup failure: config defaults to SQLite, which is explicitly rejected in the Vercel runtime, and the engine is initialized at import. This does not establish the root frontend document's HTTP 500 cause. No invocation stack trace was available; this is source-supported, not runtime-confirmed. Adding a database URL alone is unsafe because the current SQLAlchemy schema differs from the hosted Supabase schema.

Past CI/build success is not current production acceptance. See:

- [`PRODUCTION_AUDIT.md`](PRODUCTION_AUDIT.md) — source and hosted resource findings.
- [`PRODUCTION_REMEDIATION_PLAN.md`](PRODUCTION_REMEDIATION_PLAN.md) — ordered gates, constraints, blockers.
- [`FEATURE_IMPLEMENTATION_MATRIX.md`](FEATURE_IMPLEMENTATION_MATRIX.md) — honest capability status.
- [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md) — risks and tests still required.
- [`PRODUCTION_TEST_REPORT.md`](PRODUCTION_TEST_REPORT.md) — executed production checks and acceptance decision.
- [`PRODUCTION_ENVIRONMENT_REFERENCE.md`](PRODUCTION_ENVIRONMENT_REFERENCE.md) — environment responsibilities and secret handling.
- [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md) — current repository/provider status.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md), [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md).

## Local development (legacy backend path)

The current local SQLite/API path supports development but is **not** proof of compatibility with the hosted Supabase database.

```bash
cd backend
python -m venv .venv
# activate the environment for your shell
pip install -r requirements.txt
DATABASE_URL=sqlite:///./data/aviator.db uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

In another shell:

```bash
cd frontend
npm install
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 npm run dev
```

Do not use real credentials or production secrets in local `.env` files. Frontend needs same-origin routing for production. See `.env.example` and docs, but treat production config as blocked until schema/auth cutover is tested.

## Tests

```bash
cd backend && python -m pytest -q
cd frontend && npm run lint && npx tsc --noEmit && npm run build
```

These tests do not constitute production acceptance unless their results are executed and reported against the current branch and environment. No claim of current test pass is made here.

## Repository layout

- `backend/` — FastAPI API, SQLAlchemy legacy models, services and tests.
- `frontend/` — Next.js dashboard and Supabase Auth client paths.
- `supabase/` — versioned migrations and Edge Functions.
- `docs/` — architecture, deployment, user guidance.

## Data-source and legal boundary

Use only authorized, documented data sources and integrations. Do not scrape private endpoints, bypass authentication, or infer undocumented operator protocols. Historical/imported and simulated records must be labeled with their true provenance.
