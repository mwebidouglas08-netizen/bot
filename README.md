# Aviator Analysis Platform

Existing Aviator round monitoring, fairness verification, and strategy simulation platform built from local compiled Aviator bundle inspection. Supabase project BOT is active and its schema/RLS migrations and Edge Functions are installed. Vercel and worker deployment plus end-to-end Auth/Realtime/API cutover are still incomplete; this is not yet production-ready.

## Current integration status
- Supabase schema/RLS migration files, SSR/browser clients, Auth UI, worker-side helper, and conservative fairness/health Edge Functions are present.
- Existing FastAPI/SQLAlchemy dashboard remains available; full API/Auth/data cutover is pending.
- Backend tests (18), frontend lint/typecheck/build and static migration checks passed locally. Hosted DB/RLS/Realtime, Docker, worker, and cloud deployments were not verified.
- Real-money execution is disabled. No authorized operator API was provided.

See `SUPABASE_INTEGRATION_PLAN.md`, `AUDIT_REPORT.md`, `SECURITY_AUDIT.md`, `TEST_REPORT.md`, and `DEPLOYMENT.md` for exact readiness and blockers.

## What this is
- FastAPI backend for round ingestion, fairness checks, risk-managed simulations, analytics, and WebSocket status.
- Next.js dashboard for overview, live monitor, history, fairness verification, simulator, risk, analytics, logs, and settings.
- PostgreSQL-ready persistence (SQLite default for local dev).
- Docker/Docker Compose deployment.

## What this is NOT
- Not a crash-point predictor.
- Not a guaranteed-profit system.
- Not an undocumented real-money betting bot.
- Real-money execution is disabled and guarded by default.

## Verified bundle findings (local evidence)
Source inspected: `main.7fb4073b79ec5818.split (1).js` (compiled Aviator bundle).

Verified indicators:
- `webpackChunkng_aviator`
- version `v4.2.116-hotfix-3`
- SmartFox/SFS2X + `ExtensionRequest` usage
- Round states: `Bet`/`Run`/`End` (`Ss.Bet=1, Run=2, End=3`)
- Commands/responses include `bet`, `cashOut`, `cancelBet`, `roundFairnessResponse`, `serverSeedResponse`, `changeState`, `currentBetsInfo`, `updateCurrentBets`, `x` (crash)
- Fairness fields shown: `serverSeed`, player seeds, `seedSHA256`, `partSeedHexNumber`, `partSeedDecimalNumber`, `result`
- Client seed storage/generation present (`__av_gs`, random/manual seed)

Fairness sample status:
- The provided sample's decimal/hex and 52-bit crash formula with 3% edge can reproduce `9.51x` (plausible).
- The full preimage/concatenation is **not independently proven** from the local bundle/sample alone.
- The verifier therefore supports explicit algorithms and returns `INSUFFICIENT_DATA` when proof is missing. It does not guess.

See `docs/ARCHITECTURE.md` and `DEVELOPMENT_STATUS.md`.

## Project structure
```text
backend/                 FastAPI app, services, models, tests
frontend/                Next.js dashboard
docs/                    Architecture, deployment, user guide
main.7fb4073b79ec5818.split (1).js  Original inspected bundle (evidence)
docker-compose.yml
.env.example
```

## Quick start (local)
### 1) Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
set DATABASE_URL=sqlite:///./data/aviator.db
set ADMIN_USERNAME=admin
set ADMIN_PASSWORD=change-me-strong-password
set SECRET_KEY=change-me-in-production
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 2) Frontend
```powershell
cd frontend
npm install
set NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
set NEXT_PUBLIC_WS_URL=ws://localhost:8000/ws/live
npm run dev
```

Open http://localhost:3000 (API docs at http://localhost:8000/docs).

## Tests
```powershell
cd backend
python -m pytest -q
```

## API (main)
- `GET /api/health` / `GET /api/health/monitor`
- `POST /api/auth/login`
- `GET/POST /api/rounds`, `POST /api/rounds/import`
- `POST /api/fairness/verify`, `GET /api/fairness/records`
- `POST /api/strategies/simulate`, `GET /api/strategies/sessions`
- `GET /api/analytics/overview`, `GET /api/analytics/distribution`
- `GET/PUT /api/settings`
- `WS /ws/live`

## Security
- Passwords hashed (PBKDF2-SHA256).
- JWT admin auth for sensitive actions.
- Rate limiting.
- Input validation via Pydantic.
- CORS restricted by env.
- No secrets committed; use `.env`.
- Real-money execution disabled by default.

## Deployment
See `docs/DEPLOYMENT.md`.

## Repository workflow
This work uses the existing GitHub repository and branch. Do not reinitialize the repository or replace its remote/history. CI is configured in `.github/workflows/ci.yml`.

## Legal / safety note
Use only with authorized data sources and compliant operator integrations. This project does not bypass authentication, does not exploit undocumented endpoints, and does not automate real-money betting.
"# bot" 
