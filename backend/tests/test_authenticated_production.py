"""Opt-in authenticated workflow tests for a dedicated non-production Supabase project.

Run with environment variables supplied by a secret manager (never put tokens in CLI
arguments or commit a .env file):
  PRODUCTION_API_BASE_URL=https://... \
  SUPABASE_ADMIN_ACCESS_TOKEN=... SUPABASE_USER_A_ACCESS_TOKEN=... \
  SUPABASE_USER_B_ACCESS_TOKEN=... pytest -q tests/test_authenticated_production.py

These tests mutate data: only use dedicated test users and an isolated staging project.
"""
from __future__ import annotations

import os
import uuid

import pytest
import httpx


BASE_URL = os.getenv("PRODUCTION_API_BASE_URL", "").rstrip("/")
ADMIN_TOKEN = os.getenv("SUPABASE_ADMIN_ACCESS_TOKEN", "")
USER_A_TOKEN = os.getenv("SUPABASE_USER_A_ACCESS_TOKEN", "")
USER_B_TOKEN = os.getenv("SUPABASE_USER_B_ACCESS_TOKEN", "")
REQUIRED = (BASE_URL, ADMIN_TOKEN, USER_A_TOKEN, USER_B_TOKEN)
pytestmark = pytest.mark.skipif(not all(REQUIRED), reason="dedicated Supabase integration credentials not configured")


def api(method: str, path: str, token: str, **kwargs):
    return httpx.request(
        method,
        f"{BASE_URL}/api/{path.lstrip('/')}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30,
        **kwargs,
    )


def test_admin_import_persists_and_normal_user_cannot_import():
    external_id = f"auth-test-{uuid.uuid4().hex}"
    record = [{"round_id": external_id, "timestamp": "2025-01-02T03:04:05Z", "multiplier": 2.25, "status": "completed"}]
    created = api("POST", "rounds/import", ADMIN_TOKEN, json=record)
    assert created.status_code == 200, created.text
    result = created.json()
    assert result.get("created", result.get("imported", 0)) >= 1
    assert result.get("source_type", "historical_import") == "historical_import"

    persisted = api("GET", "rounds?limit=1000&search=" + external_id, USER_A_TOKEN)
    assert persisted.status_code == 200, persisted.text
    matches = [row for row in persisted.json() if row.get("round_id") == external_id]
    assert matches and matches[0].get("source") == "historical_import"

    denied = api("POST", "rounds/import", USER_A_TOKEN, json=[{
        "round_id": f"normal-user-denied-{uuid.uuid4().hex}", "multiplier": 1.5, "status": "completed"
    }])
    assert denied.status_code == 403, denied.text


def test_fairness_history_and_saved_simulation_are_owner_scoped():
    marker = f"fairness-owner-{uuid.uuid4().hex}"
    verification = api("POST", "fairness/verify", USER_A_TOKEN, json={"round_id": marker})
    assert verification.status_code == 200, verification.text
    assert verification.json().get("verification_status") == "INSUFFICIENT_DATA"

    records_a = api("GET", "fairness/records?limit=1000", USER_A_TOKEN)
    records_b = api("GET", "fairness/records?limit=1000", USER_B_TOKEN)
    assert records_a.status_code == 200, records_a.text
    assert records_b.status_code == 200, records_b.text
    assert any(row.get("round_id") == marker for row in records_a.json())
    assert all(row.get("round_id") != marker for row in records_b.json())

    simulation = api("POST", "strategies/simulate", USER_A_TOKEN, json={
        "strategy": {"name": "isolated-test", "base_stake": 1, "cashout_target": 1.5,
                     "stop_loss": 10, "max_exposure": 10, "max_rounds": 2},
        "rounds": [2.0, 1.0], "source": "provided", "starting_bankroll": 20,
        "save_session": True,
    })
    assert simulation.status_code == 200, simulation.text
    session_id = simulation.json().get("session_id")
    assert session_id
    owner = api("GET", f"strategies/sessions/{session_id}", USER_A_TOKEN)
    other = api("GET", f"strategies/sessions/{session_id}", USER_B_TOKEN)
    assert owner.status_code == 200, owner.text
    assert other.status_code == 404, other.text
