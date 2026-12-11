from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ...config import get_settings
from ...database import database_status
from ...services.game_monitor import monitor_state

router = APIRouter()


def _auth_status() -> dict[str, str]:
    settings = get_settings()
    configured = bool(settings.supabase_url and settings.supabase_anon_key)
    return {"status": "configured" if configured else "not_configured"}


def _monitor_status() -> dict[str, str | None | bool]:
    settings = get_settings()
    source = monitor_state.source or settings.monitor_source
    detail = (monitor_state.last_error or "").lower()
    if "unauthorized" in detail or "forbidden" in detail:
        status = "UNAUTHORIZED"
    elif source == "authorized_api" and detail:
        status = "SOURCE_UNAVAILABLE"
    elif detail:
        status = "DEGRADED"
    elif source == "import" and not monitor_state.last_round_id:
        status = "NO_DATA"
    elif source == "simulated":
        status = "DEGRADED"
    elif monitor_state.connected:
        status = "CONNECTED"
    elif monitor_state.running:
        status = "CONNECTING"
    else:
        status = "DISCONNECTED"
    return {
        "status": status,
        "source": source,
        "synthetic": source == "simulated",
        "last_heartbeat": monitor_state.last_heartbeat.isoformat() if monitor_state.last_heartbeat else None,
    }


def _checks() -> dict[str, dict[str, str | None | bool]]:
    return {
        "database": database_status(),
        "authentication": _auth_status(),
        "monitoring": _monitor_status(),
        # Realtime service health is not locally introspectable; never infer it from config.
        "realtime": {"status": "not_verified"},
        "worker": {"status": "running" if monitor_state.running else "not_running"},
    }


@router.get("/health")
def health():
    """Liveness endpoint: the process is alive even when dependencies are degraded."""
    settings = get_settings()
    checks = _checks()
    return {
        "status": "ok",
        "readiness": "ready" if checks["database"]["status"] == "connected" and (settings.app_env.lower() != "production" or checks["authentication"]["status"] == "configured") else "degraded",
        "app": settings.app_name,
        "env": settings.app_env,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "real_money_enabled": settings.real_money_enabled,
        "real_money_ready": settings.real_money_ready,
        "real_money_guard_reason": settings.real_money_guard_reason or "Real-money execution disabled/guarded.",
    }


@router.get("/health/ready")
def readiness():
    """Readiness requires a successful round-trip to the configured database."""
    settings = get_settings()
    checks = _checks()
    ready = checks["database"]["status"] == "connected" and (settings.app_env.lower() != "production" or checks["authentication"]["status"] == "configured")
    status_code = 200 if ready else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ready" if ready else "not_ready",
            "app": settings.app_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "checks": checks,
        },
    )


@router.get("/health/monitor")
def monitor_health():
    state = _monitor_status()
    return {
        **state,
        "running": monitor_state.running,
        "connected": monitor_state.connected,
        "last_round_id": monitor_state.last_round_id,
        "last_error": monitor_state.last_error,
        "total_ingested": monitor_state.total_ingested,
    }
