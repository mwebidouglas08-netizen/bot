
from __future__ import annotations

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import get_settings
from .database import Base, DatabaseUnavailableError, engine, SessionLocal
from .models import models  # noqa: F401
from .models.models import Round, MonitoringEvent
from .security.auth import ensure_admin_user
from .security.supabase_auth import require_supabase_user
from .security.rate_limit import rate_limit_dependency
from .services.game_monitor import monitor_loop, monitor_state
from .api.routes import health, auth, rounds, fairness, strategies, analytics, settings as settings_route, odibet


class ConnectionManager:
    def __init__(self) -> None:
        self.active: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active:
            self.active.remove(websocket)

    async def broadcast(self, message: dict) -> None:
        dead = []
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


async def ws_publisher(stop_event: asyncio.Event) -> None:
    last_round_id = None
    while not stop_event.is_set():
        db = SessionLocal()
        try:
            latest = db.query(Round).order_by(Round.timestamp.desc(), Round.id.desc()).first()
            payload = {
                "type": "status",
                "timestamp": datetime.utcnow().isoformat(),
                "monitor": {
                    "running": monitor_state.running,
                    "connected": monitor_state.connected,
                    "source": monitor_state.source,
                    "last_round_id": monitor_state.last_round_id,
                    "last_error": monitor_state.last_error,
                    "last_heartbeat": monitor_state.last_heartbeat.isoformat() if monitor_state.last_heartbeat else None,
                },
                "latest_round": {
                    "round_id": latest.round_id,
                    "multiplier": latest.multiplier,
                    "status": latest.status,
                    "source": latest.source,
                    "timestamp": latest.timestamp.isoformat() if latest and latest.timestamp else None,
                } if latest else None,
            }
            await manager.broadcast(payload)
            if latest and latest.round_id != last_round_id:
                last_round_id = latest.round_id
                await manager.broadcast({"type": "round", "round": payload["latest_round"]})
        except Exception:
            pass
        finally:
            db.close()
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.monitor_task = None
    app.state.ws_task = None
    app.state.stop_event = None

    # Never run long-lived workers on Vercel serverless.
    if os.getenv("VERCEL") == "1":
        yield
        return

    is_production = settings.app_env.lower() == "production"
    run_worker = bool(settings.run_monitor_worker)

    # Local dev: bootstrap local schema/admin and run monitor+ws publisher.
    if not is_production:
        if engine is not None:
            Base.metadata.create_all(bind=engine)
            ensure_admin_user()
            stop_event = asyncio.Event()
            app.state.stop_event = stop_event
            app.state.monitor_task = asyncio.create_task(monitor_loop(stop_event))
            app.state.ws_task = asyncio.create_task(ws_publisher(stop_event))
        yield
    else:
        # Production: do not mutate schema. Start monitor only when explicitly enabled on a persistent host.
        if run_worker and engine is not None:
            stop_event = asyncio.Event()
            app.state.stop_event = stop_event
            app.state.monitor_task = asyncio.create_task(monitor_loop(stop_event))
            # WS publisher is only useful for local legacy WS clients; skip in production.
        yield

    stop_event = getattr(app.state, "stop_event", None)
    if stop_event:
        stop_event.set()
    for name in ("monitor_task", "ws_task"):
        task = getattr(app.state, name, None)
        if task:
            try:
                await task
            except Exception:
                pass


settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
)


@app.exception_handler(DatabaseUnavailableError)
async def database_unavailable_handler(request: Request, exc: DatabaseUnavailableError):
    return JSONResponse(
        status_code=503,
        content={
            "status": "unavailable",
            "detail": str(exc),
            "request_id": getattr(request.state, "request_id", None),
        },
        headers={"Retry-After": "5"},
    )


@app.middleware("http")
async def request_metadata(request: Request, call_next):
    try:
        request_id = str(UUID(request.headers.get("X-Request-ID", "")))
    except (ValueError, TypeError):
        request_id = str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if settings.app_env.lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# basic rate limit dependency on API routes
app.router.dependencies.append(Depends(rate_limit_dependency))

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(auth.router, prefix="/api", tags=["auth"])
app.include_router(rounds.router, prefix="/api", tags=["rounds"])
app.include_router(fairness.router, prefix="/api", tags=["fairness"])
app.include_router(strategies.router, prefix="/api", tags=["strategies"])
app.include_router(analytics.router, prefix="/api", tags=["analytics"])
app.include_router(settings_route.router, prefix="/api", tags=["settings"])
app.include_router(odibet.router, prefix="/api", tags=["odibet"])


@app.get("/api/auth/supabase/me")
def supabase_me(user: dict = Depends(require_supabase_user)):
    """Session-validation endpoint for clients using Supabase Auth during migration."""
    return {"user": user}


@app.get("/")
def root():
    return {"name": settings.app_name, "status": "ok", "docs": "/docs"}


@app.websocket("/ws/live")
async def ws_live(websocket: WebSocket):
    # Optional token via query param; allow anonymous read-only status for local dev.
    await manager.connect(websocket)
    try:
        await websocket.send_json({
            "type": "hello",
            "timestamp": datetime.utcnow().isoformat(),
            "message": "Connected to Aviator Analysis Platform live feed (read-only).",
        })
        while True:
            # Keep alive; we don't accept commands over websocket.
            msg = await websocket.receive_text()
            # ignore client messages; respond with pong
            await websocket.send_json({"type": "pong", "received": msg[:200]})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)

