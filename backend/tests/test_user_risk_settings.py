from __future__ import annotations

import pytest
from fastapi import HTTPException

from app.services import user_risk_settings


def test_risk_settings_are_read_from_current_users_row(monkeypatch):
    class Client:
        def __init__(self, token):
            assert token == "jwt"
        def select(self, table, filters, *, columns):
            assert table == "risk_settings"
            assert filters == {"user_id": "eq.user-id"}
            assert "max_session_duration" in columns
            return [{
                "max_stake": "8.25",
                "max_session_exposure": "70",
                "max_session_loss": "20",
                "max_daily_loss": "35",
                "max_consecutive_losses": 4,
                "max_rounds": 75,
                "max_session_duration": "01:30:00",
            }]

    monkeypatch.setattr(user_risk_settings, "SupabaseUserClient", Client)
    result = user_risk_settings.get_user_risk_settings({"user_id": "user-id", "access_token": "jwt"})
    assert result == {
        "max_stake": 8.25,
        "max_session_exposure": 70.0,
        "max_session_loss": 20.0,
        "max_daily_loss": 35.0,
        "max_consecutive_losses": 4,
        "max_rounds_per_session": 75,
        "max_session_minutes": 90,
    }


def test_risk_settings_are_upserted_with_owner_id_and_audit(monkeypatch):
    calls = []
    class Client:
        def __init__(self, token):
            assert token == "jwt"
        def upsert(self, table, row, *, on_conflict):
            calls.append(("upsert", table, row, on_conflict))
            return [row]
        def insert(self, table, row):
            calls.append(("insert", table, row))
            return [row]
        def select(self, table, filters, *, columns):
            return [{
                "max_stake": "5.00", "max_session_exposure": "90",
                "max_session_loss": "20", "max_daily_loss": "40",
                "max_consecutive_losses": 4, "max_rounds": 80,
                "max_session_duration": "45 minutes",
            }]

    monkeypatch.setattr(user_risk_settings, "SupabaseUserClient", Client)
    result = user_risk_settings.update_user_risk_settings(
        {"user_id": "user-id", "access_token": "jwt"},
        {"max_stake": 5.0, "max_rounds_per_session": 80, "max_session_minutes": 45},
    )
    assert result["max_stake"] == 5.0
    assert result["max_rounds_per_session"] == 80
    assert calls[0] == (
        "upsert", "risk_settings",
        {"user_id": "user-id", "max_stake": 5.0, "max_rounds": 80, "max_session_duration": "45 minutes"},
        "user_id",
    )
    assert calls[1][0:2] == ("insert", "audit_logs")
    assert calls[1][2]["user_id"] == "user-id"


def test_risk_settings_cannot_exceed_deployment_caps(monkeypatch):
    class Client:
        def __init__(self, token):
            raise AssertionError("must reject before making a request")

    monkeypatch.setattr(user_risk_settings, "SupabaseUserClient", Client)
    with pytest.raises(HTTPException) as exc:
        user_risk_settings.update_user_risk_settings(
            {"user_id": "user-id", "access_token": "jwt"},
            {"max_stake": 1e9},
        )
    assert exc.value.status_code == 422
