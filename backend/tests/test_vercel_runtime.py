import asyncio

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_vercel_runtime_rejects_ephemeral_sqlite(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")

    with pytest.raises(ValidationError, match="durable external DATABASE_URL"):
        Settings(database_url="sqlite:///./data/aviator.db")


def test_vercel_runtime_accepts_external_postgres_url(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")

    settings = Settings(database_url="postgresql+psycopg2://user:pass@db.example/aviator")

    assert settings.database_url.startswith("postgresql+")


def test_vercel_lifespan_skips_local_bootstrap_and_background_tasks(monkeypatch):
    from app.main import app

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
