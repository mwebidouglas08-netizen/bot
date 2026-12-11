import asyncio

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app


def test_vercel_sqlite_is_reported_as_not_configured(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./data/aviator.db")
    get_settings.cache_clear()
    monkeypatch.setattr("app.database.engine", None)

    from app.database import database_status

    assert Settings(database_url="sqlite:///./data/aviator.db").database_url.startswith("sqlite")
    assert database_status()["status"] == "not_configured"
    with TestClient(app) as client:
        response = client.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_vercel_missing_database_keeps_liveness_but_not_readiness(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    monkeypatch.setattr("app.database.engine", None)

    with TestClient(app) as client:
        live = client.get("/api/health")
        ready = client.get("/api/health/ready")

    assert live.status_code == 200
    assert live.json()["status"] == "ok"
    assert live.json()["readiness"] == "degraded"
    assert live.json()["checks"]["database"]["status"] == "not_configured"
    assert ready.status_code == 503


def test_vercel_runtime_accepts_external_postgres_url(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings(database_url="postgresql+psycopg2://user:pass@db.example/aviator")
    assert settings.database_url.startswith("postgresql+")


def test_vercel_without_database_stays_alive_and_reports_not_ready(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    get_settings.cache_clear()
    monkeypatch.setattr("app.database.engine", None)

    with TestClient(app) as client:
        live = client.get("/api/health")
        ready = client.get("/api/health/ready")

    assert live.status_code == 200
    assert live.json()["env"] == "production"
    assert live.json()["readiness"] == "degraded"
    assert live.json()["checks"]["database"]["status"] == "not_configured"
    assert ready.status_code == 503
    get_settings.cache_clear()


def test_production_jwt_refuses_weak_default_secret(monkeypatch):
    from fastapi import HTTPException
    from app.security.auth import create_access_token

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    get_settings.cache_clear()

    with pytest.raises(HTTPException) as exc_info:
        create_access_token("test", "admin")
    assert exc_info.value.status_code == 503
    get_settings.cache_clear()


def test_supabase_auth_validates_remotely_and_ignores_user_metadata_roles(monkeypatch):
    import json
    from app.security.auth import _validate_supabase_access_token

    class FakeResponse:
        def __init__(self, value): self.value = value
        def __enter__(self): return self
        def __exit__(self, *args): return None
        def read(self): return json.dumps(self.value).encode()

    responses = [
        {"id": "user-uuid", "email": "analyst@example.test", "app_metadata": {"role": "admin"}, "user_metadata": {"role": "admin"}},
        [{"role": "user"}],
    ]
    def fake_urlopen(request, timeout):
        assert timeout == 5
        return FakeResponse(responses.pop(0))
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    identity = _validate_supabase_access_token("opaque-access-token", "https://example.supabase.co", "anon-key")
    assert identity["user_id"] == "user-uuid"
    assert identity["role"] == "user"
    assert identity["auth_provider"] == "supabase"


def test_vercel_lifespan_skips_local_bootstrap_and_background_tasks(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Vercel request runtime must not bootstrap local state or workers")

    monkeypatch.setattr("app.main.Base.metadata.create_all", fail_if_called)
    monkeypatch.setattr("app.main.ensure_admin_user", fail_if_called)

    async def run_lifespan():
        async with app.router.lifespan_context(app):
            assert app.state.monitor_task is None
            assert app.state.ws_task is None

    asyncio.run(run_lifespan())
