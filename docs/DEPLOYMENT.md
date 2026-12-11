# Legacy Local/Docker Deployment Notes

For the current Supabase/Vercel/Railway readiness and actual blocker status, see the repository-root [`DEPLOYMENT.md`](../DEPLOYMENT.md). The commands below describe the retained legacy local FastAPI/SQLAlchemy app and are not proof of hosted deployment.

## Local (SQLite, quickest)
### Backend
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy ..\.env.example ..\.env  # edit values
$env:DATABASE_URL="sqlite:///./data/aviator.db"
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Frontend
```powershell
cd frontend
npm install
$env:NEXT_PUBLIC_API_BASE_URL="http://localhost:8000"
$env:NEXT_PUBLIC_WS_URL="ws://localhost:8000/ws/live"
npm run dev
```

## Docker Compose (local/Postgres)
```powershell
docker compose up --build
```
Frontend: http://localhost:3000  
Backend: http://localhost:8000/docs

## Production split deployment

### Backend + Postgres (Railway/Render)
- Deploy `backend/` as a Docker service.
- Set env vars:
  - `DATABASE_URL` (Postgres connection string)
  - `SECRET_KEY` (strong random value)
  - `ADMIN_USERNAME`, `ADMIN_PASSWORD` (strong)
  - `CORS_ORIGINS` (your Vercel domain)
  - `REAL_MONEY_ENABLED=false` (keep false)
- Expose port 8000.
- Health check: `GET /api/health`.
- Run as a persistent web service (not serverless) because monitor loop + WebSocket require long-lived process.

### Frontend (Vercel)
- Import `frontend/` project.
- Build command: `npm run build`
- Output: Next.js default.
- Env vars:
  - `NEXT_PUBLIC_API_BASE_URL=https://your-backend.example.com`
  - `NEXT_PUBLIC_WS_URL=wss://your-backend.example.com/ws/live`

## Post-deploy checks
- Frontend loads.
- `/api/health` returns ok.
- Login works.
- Rounds import/list works.
- Fairness verify works.
- Simulation runs and saves.
- WebSocket connects (`/ws/live`).
- Monitor heartbeat updates.
- Data persists after restart (Postgres).

## Real-money gate (must remain closed by default)
Do not enable real-money execution. A documented operator API, legal/ToS review, idempotent settlement reconciliation, and independent testing are required before any real-money integration.
