
from __future__ import annotations

import json
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...config import get_settings
from ...database import get_db
from ...models.models import AuditLog
from ...schemas.common import SettingsOut, SettingsUpdate
from ...security.auth import require_admin

router = APIRouter()

# Runtime-overridable settings (in-memory). Env/config remains source of defaults.
RUNTIME_OVERRIDES: dict = {}


def _effective():
    s = get_settings()
    data = {
        "app_name": s.app_name,
        "app_env": s.app_env,
        "monitor_source": s.monitor_source,
        "real_money_enabled": s.real_money_enabled,
        "real_money_ready": s.real_money_ready,
        "real_money_guard_reason": (s.real_money_guard_reason or "Real-money execution disabled/guarded."),
        "max_stake": s.max_stake,
        "max_session_exposure": s.max_session_exposure,
        "max_session_loss": s.max_session_loss,
        "max_daily_loss": s.max_daily_loss,
        "max_consecutive_losses": s.max_consecutive_losses,
        "max_rounds_per_session": s.max_rounds_per_session,
        "max_session_minutes": s.max_session_minutes,
    }
    data.update(RUNTIME_OVERRIDES)
    # real money cannot be enabled at runtime via API
    data["real_money_enabled"] = s.real_money_enabled
    data["real_money_ready"] = s.real_money_ready
    data["real_money_guard_reason"] = (s.real_money_guard_reason or "Real-money execution disabled/guarded.")
    return data


@router.get("/settings", response_model=SettingsOut)
def get_settings_route():
    return SettingsOut(**_effective())


@router.put("/settings", response_model=SettingsOut)
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    updates = payload.model_dump(exclude_none=True)
    # never allow real-money enablement through API
    updates.pop("real_money_enabled", None)
    updates.pop("authorized_operator_api_key", None)
    RUNTIME_OVERRIDES.update(updates)

    # apply monitor source to settings object for current process
    s = get_settings()
    if "monitor_source" in updates:
        s.monitor_source = updates["monitor_source"]
    for k in ["max_stake","max_session_exposure","max_session_loss","max_daily_loss","max_consecutive_losses","max_rounds_per_session","max_session_minutes"]:
        if k in updates:
            setattr(s, k, updates[k])

    db.add(AuditLog(actor=user["username"], action="settings_updated", target="settings", detail_json=json.dumps(updates)))
    db.commit()
    return SettingsOut(**_effective())
