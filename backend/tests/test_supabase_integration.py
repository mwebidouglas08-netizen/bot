import pytest
from datetime import datetime
try:
    from zoneinfo import ZoneInfo
except Exception:
    import pytest
    pytest.skip("zoneinfo not available on this Python", allow_module_level=True)

from app.services.supabase_client import SupabaseNotConfigured, SupabaseService, SupabaseUserClient
from app.services.supabase_worker_store import parse_timestamp, SupabaseWorkerStore


def test_service_requires_server_credentials(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)
    with pytest.raises(SupabaseNotConfigured):
        SupabaseService()


def test_user_client_forwards_bearer_jwt_for_rls(monkeypatch):
    import httpx

    calls = {}
    class Response:
        content = b'"session-id"'
        def raise_for_status(self): pass
        def json(self): return "session-id"

    def post(url, **kwargs):
        calls.update(url=url, **kwargs)
        return Response()

    monkeypatch.setenv("SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "publishable")
    monkeypatch.delenv("NEXT_PUBLIC_SUPABASE_ANON_KEY", raising=False)
    monkeypatch.setattr(httpx, "post", post)
    client = SupabaseUserClient("verified-user-jwt")
    assert client.rpc("save_simulation", {"p_simulation": {"session": {}, "bets": []}}) == "session-id"
    assert calls["url"] == "https://project.supabase.co/rest/v1/rpc/save_simulation"
    assert calls["headers"]["Authorization"] == "Bearer verified-user-jwt"
    assert calls["headers"]["apikey"] == "publishable"


def test_parse_timestamp_normalizes_utc():
    got = parse_timestamp(datetime(2025, 1, 1, 3, 0, tzinfo=ZoneInfo("Africa/Nairobi")))
    assert got == "2025-01-01T00:00:00+00:00"
    assert parse_timestamp(None) is None


def test_worker_rejects_invalid_data_before_io():
    class NoIO:
        def insert(self, *args, **kwargs):
            raise AssertionError("invalid payload must be rejected before network I/O")
    worker = SupabaseWorkerStore(NoIO())
    with pytest.raises(ValueError):
        worker.ingest_round(external_round_id="r", multiplier=0.5, status="completed", source_type="historical_import")
    with pytest.raises(ValueError):
        worker.ingest_round(external_round_id="r", multiplier=1.25, status="done", source_type="historical_import")


def test_worker_normalizes_and_uses_idempotent_external_key():
    class Capture:
        def __init__(self): self.args = None
        def insert(self, *args, **kwargs): self.args = (args, kwargs); return {"id": "new"}
    client = Capture()
    worker = SupabaseWorkerStore(client)
    result = worker.ingest_round(external_round_id="round-1", multiplier="1.50", status="completed",
        source_type="historical_import", source_timestamp="2025-01-01T03:00:00+03:00")
    assert result == {"id": "new"}
    args, kwargs = client.args
    assert args[0] == "rounds"
    assert args[1]["source_timestamp"] == "2025-01-01T00:00:00+00:00"
    assert kwargs["on_conflict"] == "external_round_id"
