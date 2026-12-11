
from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter

from ...config import get_settings
from ...schemas.common import HealthResponse
from ...services.game_monitor import monitor_state

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    s = get_settings()
    return HealthResponse(
        status="ok",
        app=s.app_name,
        env=s.app_env,
        timestamp=datetime.utcnow(),
        real_money_enabled=s.real_money_enabled,
        real_money_ready=s.real_money_ready,
        real_money_guard_reason=s.real_money_guard_reason or "Real-money execution disabled/guarded.",
    )


@router.get("/health/monitor")
def monitor_health():
    return {
        "running": monitor_state.running,
        "connected": monitor_state.connected,
        "source": monitor_state.source,
        "last_heartbeat": monitor_state.last_heartbeat.isoformat() if monitor_state.last_heartbeat else None,
        "last_round_id": monitor_state.last_round_id,
        "last_error": monitor_state.last_error,
        "total_ingested": monitor_state.total_ingested,
    }
