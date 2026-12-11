from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException

from ..config import get_settings
from .supabase_client import SupabaseUserClient

_SUPABASE_DEFAULTS = {
    "max_stake": 10.0,
    "max_session_exposure": 100.0,
    "max_session_loss": 25.0,
    "max_daily_loss": 50.0,
    "max_consecutive_losses": 5,
    "max_rounds_per_session": 100,
    "max_session_minutes": 60,
}


def _duration_minutes(value: Any, default: int) -> int:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return max(1, int(value))
    text = str(value).strip()
    clock = re.fullmatch(r"(?:(\d+) days? )?(\d+):(\d{2}):(\d{2})(?:\.\d+)?", text)
    if clock:
        days, hours, minutes, _seconds = (int(part or 0) for part in clock.groups())
        return max(1, days * 1440 + hours * 60 + minutes)
    words = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)", text, re.IGNORECASE)
    if words:
        count = float(words.group(1))
        unit = words.group(2).lower()
        return max(1, int(count * (60 if unit.startswith(("hour", "hr")) else 1)))
    return default


def _values_from_row(row: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any]:
    return {
        "max_stake": float(row.get("max_stake", defaults["max_stake"])),
        "max_session_exposure": float(row.get("max_session_exposure", defaults["max_session_exposure"])),
        "max_session_loss": float(row.get("max_session_loss", defaults["max_session_loss"])),
        "max_daily_loss": float(row.get("max_daily_loss", defaults["max_daily_loss"])),
        "max_consecutive_losses": int(row.get("max_consecutive_losses", defaults["max_consecutive_losses"])),
        "max_rounds_per_session": int(row.get("max_rounds", defaults["max_rounds_per_session"])),
        "max_session_minutes": _duration_minutes(row.get("max_session_duration"), defaults["max_session_minutes"]),
    }


def get_user_risk_settings(user: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    user_id = user.get("user_id")
    access_token = user.get("access_token")
    if not user_id or not access_token:
        # Local compatibility mode only. Supabase sessions always carry a verified id/token.
        return {
            "max_stake": settings.max_stake,
            "max_session_exposure": settings.max_session_exposure,
            "max_session_loss": settings.max_session_loss,
            "max_daily_loss": settings.max_daily_loss,
            "max_consecutive_losses": settings.max_consecutive_losses,
            "max_rounds_per_session": settings.max_rounds_per_session,
            "max_session_minutes": settings.max_session_minutes,
        }
    try:
        rows = SupabaseUserClient(access_token).select(
            "risk_settings",
            {"user_id": f"eq.{user_id}"},
            columns="max_stake,max_session_exposure,max_session_loss,max_daily_loss,max_consecutive_losses,max_rounds,max_session_duration",
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Risk settings could not be loaded from the authenticated Supabase account.") from exc
    return _values_from_row(rows[0], _SUPABASE_DEFAULTS) if rows else dict(_SUPABASE_DEFAULTS)


def update_user_risk_settings(user: dict[str, Any], updates: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    user_id = user.get("user_id")
    access_token = user.get("access_token")
    if not user_id or not access_token:
        raise HTTPException(status_code=401, detail="A verified Supabase account is required to persist risk settings.")

    caps = {
        "max_stake": settings.max_stake,
        "max_session_exposure": settings.max_session_exposure,
        "max_session_loss": settings.max_session_loss,
        "max_daily_loss": settings.max_daily_loss,
        "max_consecutive_losses": settings.max_consecutive_losses,
        "max_rounds_per_session": settings.max_rounds_per_session,
        "max_session_minutes": settings.max_session_minutes,
    }
    values = {key: updates[key] for key in caps if key in updates and updates[key] is not None}
    for key, value in values.items():
        if value > caps[key]:
            raise HTTPException(status_code=422, detail=f"{key} cannot exceed the deployment risk ceiling ({caps[key]}).")

    payload: dict[str, Any] = {"user_id": user_id}
    field_map = {
        "max_stake": "max_stake",
        "max_session_exposure": "max_session_exposure",
        "max_session_loss": "max_session_loss",
        "max_daily_loss": "max_daily_loss",
        "max_consecutive_losses": "max_consecutive_losses",
        "max_rounds_per_session": "max_rounds",
    }
    for source, target in field_map.items():
        if source in values:
            payload[target] = values[source]
    if "max_session_minutes" in values:
        payload["max_session_duration"] = f"{int(values['max_session_minutes'])} minutes"

    try:
        SupabaseUserClient(access_token).upsert("risk_settings", payload, on_conflict="user_id")
        SupabaseUserClient(access_token).insert("audit_logs", {
            "user_id": user_id,
            "action": "risk_settings_updated",
            "resource_type": "risk_settings",
            "resource_id": user_id,
            "metadata": {"updated_fields": sorted(values)},
        })
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Risk settings could not be saved to the authenticated Supabase account.") from exc
    return get_user_risk_settings(user)
