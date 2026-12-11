# Local and Isolated Development Deployment

> This file describes a retained legacy local development path. It does not document a production-ready deployment. See repository-root [`DEPLOYMENT.md`](../DEPLOYMENT.md) and the production reports before configuring a hosted environment.

## Local SQLite backend (development only)

```bash
cd backend
python -m venv .venv
# activate for your shell
pip install -r requirements.txt
export DATABASE_URL='sqlite:///./data/aviator.db'
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

On Windows PowerShell use `$env:DATABASE_URL='sqlite:///./data/aviator.db'`.

## Local frontend

```bash
cd frontend
npm install
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000 npm run dev
```

`NEXT_PUBLIC_API_BASE_URL` is unnecessary for the root Vercel deployment, which uses same-origin `/api/*` rewrites. Keep secrets out of all `NEXT_PUBLIC_*` values.

## Docker Compose

```bash
docker compose up --build
```

Review the compose file and `.env.example` before use. Never mount production secrets or data into a local/test environment. Docker build success is not production acceptance.

## Isolated database integration tests

Use a disposable Postgres/Supabase-compatible environment after mapping the backend to the normalized schema. Do not point the present legacy ORM at the production BOT database. Capture schema/data baseline and restore plan before any migration. No such hosted integration test is currently established.

## Runtime caveats

- Vercel sets `VERCEL=1`; the backend rejects SQLite and skips long-running monitor/WebSocket tasks and automatic schema bootstrap.
- The project currently has no Vercel project environment variables, and the deployed frontend returned HTTP 500.
- A persistent worker and authorized game data source are not deployed.
- Supabase Realtime DB/replication health is currently unverified and reported disconnected.
- Auth configuration readback includes the production redirect URL, but SMTP and live confirmation flows are untested.

See [`../PRODUCTION_REMEDIATION_PLAN.md`](../PRODUCTION_REMEDIATION_PLAN.md) for the staged release gates and [`../PRODUCTION_ENVIRONMENT_REFERENCE.md`](../PRODUCTION_ENVIRONMENT_REFERENCE.md) for safe variable handling.
