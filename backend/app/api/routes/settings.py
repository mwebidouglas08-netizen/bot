from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...config import get_settings
from ...database import get_db
from ...models.models import AuditLog
from ...schemas.common import SettingsOut, SettingsUpdate
from ...security.auth import get_authenticated_user_context
from ...services.user_risk_settings import get_user_risk_settings, update_user_risk_settings

router = APIRouter()

# Kept only for isolated local/legacy compatibility. Production settings are user scoped in Supabase.
RUNTIME_OVERRIDES: dict = {}


def _effective(user: dict | None = None) -> dict:
    settings = get_settings()
    data = {
        "app_name": settings.app_name,
        "app_env": settings.app_env,
        "monitor_source": settings.monitor_source,
        "real_money_enabled": settings.real_money_enabled,
        "real_money_ready": settings.real_money_ready,
        "real_money_guard_reason": settings.real_money_guard_reason or "Real-money execution disabled/guarded.",
        "max_stake": settings.max_stake,
        "max_session_exposure": settings.max_session_exposure,
        "max_session_loss": settings.max_session_loss,
        "max_daily_loss": settings.max_daily_loss,
        "max_consecutive_losses": settings.max_consecutive_losses,
        "max_rounds_per_session": settings.max_rounds_per_session,
        "max_session_minutes": settings.max_session_minutes,
    }
    if user and user.get("user_id") and user.get("access_token"):
        data.update(get_user_risk_settings(user))
    else:
        data.update(RUNTIME_OVERRIDES)
    # Real-money execution cannot be enabled through runtime settings or user preferences.
    data["real_money_enabled"] = settings.real_money_enabled
    data["real_money_ready"] = settings.real_money_ready
    data["real_money_guard_reason"] = settings.real_money_guard_reason or "Real-money execution disabled/guarded."
    return data


@router.get("/settings", response_model=SettingsOut)
def get_settings_route(user: dict = Depends(get_authenticated_user_context)):
    return SettingsOut(**_effective(user))


@router.put("/settings", response_model=SettingsOut)
def update_settings(
    payload: SettingsUpdate,
    db: Session = Depends(get_db),
    user: dict = Depends(get_authenticated_user_context),
):
    updates = payload.model_dump(exclude_none=True)
    # Monitor source is deployment-managed; the dashboard cannot switch a global worker.
    updates.pop("monitor_source", None)
    updates.pop("real_money_enabled", None)
    updates.pop("authorized_operator_api_key", None)

    if user.get("user_id") and user.get("access_token"):
        update_user_risk_settings(user, updates)
        return SettingsOut(**_effective(user))

    # Local-only compatibility path for the legacy SQLite admin workflow.
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required in local legacy mode")
    RUNTIME_OVERRIDES.update(updates)
    settings = get_settings()
    for key in (
        "max_stake", "max_session_exposure", "max_session_loss", "max_daily_loss",
        "max_consecutive_losses", "max_rounds_per_session", "max_session_minutes",
    ):
        if key in updates:
            setattr(settings, key, updates[key])
    db.add(AuditLog(
        actor=user.get("username", "admin"),
        action="settings_updated",
        target="settings",
        detail_json=json.dumps(updates),
    ))
    db.commit()
    return SettingsOut(**_effective(user))
