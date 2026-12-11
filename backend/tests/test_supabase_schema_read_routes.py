from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.api.routes.analytics import distribution, overview
from app.api.routes.fairness import list_records, verify as verify_fairness_route
from app.api.routes.rounds import import_rounds, list_rounds
from app.api.routes.strategies import list_sessions, simulate
from app.schemas.common import FairnessVerifyRequest, RoundCreate, SimulationRequest


def _live_schema_session() -> Session:
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE rounds (
                id TEXT PRIMARY KEY,
                external_round_id TEXT NOT NULL,
                crash_multiplier NUMERIC,
                round_status TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_timestamp TEXT,
                received_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                payload TEXT NOT NULL DEFAULT '{}'
            )
        """))
        connection.execute(text("""
            CREATE TABLE simulation_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                strategy_id TEXT,
                net_result NUMERIC,
                initial_balance NUMERIC,
                total_bets INTEGER,
                maximum_drawdown NUMERIC NOT NULL DEFAULT 0,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                metadata TEXT NOT NULL DEFAULT '{}'
            )
        """))
        connection.execute(text("""
            CREATE TABLE strategies (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        """))
        connection.execute(text("""
            CREATE TABLE fairness_records (
                id TEXT PRIMARY KEY,
                owner_id TEXT,
                round_id TEXT,
                server_seed_hash TEXT,
                client_seeds TEXT NOT NULL DEFAULT '[]',
                extracted_hex TEXT,
                extracted_decimal NUMERIC,
                calculated_multiplier NUMERIC,
                recorded_multiplier NUMERIC,
                hash_algorithm TEXT,
                verification_status TEXT NOT NULL,
                verification_details TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
        """))
        connection.execute(text("""
            CREATE TABLE monitoring_events (
                id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                round_id TEXT,
                event_payload TEXT NOT NULL DEFAULT '{}',
                source_type TEXT NOT NULL,
                received_at TEXT NOT NULL
            )
        """))
        connection.execute(text("""
            INSERT INTO rounds (id, external_round_id, crash_multiplier, round_status, source_type,
                                source_timestamp, received_at, created_at)
            VALUES
                ('uuid-a', 'round-a', 1.5, 'completed', 'historical_import', '2026-12-11T10:00:00+00:00', '2026-12-11T10:00:01+00:00', '2026-12-11T10:00:01+00:00'),
                ('uuid-b', 'round-b', 2.5, 'completed', 'authorized_live', '2026-12-11T10:01:00+00:00', '2026-12-11T10:01:01+00:00', '2026-12-11T10:01:01+00:00'),
                ('uuid-c', 'round-c', 10.0, 'completed', 'authorized_live', NULL, '2026-12-11T10:02:01+00:00', '2026-12-11T10:02:01+00:00')
        """))
        connection.execute(text("INSERT INTO strategies (id, name) VALUES ('strategy-a', 'sample-strategy')"))
        connection.execute(text("""
            INSERT INTO simulation_sessions (id, user_id, strategy_id, net_result, initial_balance, total_bets, status, started_at, metadata)
            VALUES ('session-a', 'owner-a', 'strategy-a', 5.25, 100, 7, 'completed', '2026-12-11T10:01:00+00:00', '{"stop_reason":"completed"}'),
                   ('session-b', 'owner-a', NULL, -1.0, 100, 3, 'completed', '2026-12-11T10:02:00+00:00', '{}')
        """))
        connection.execute(text("""
            INSERT INTO fairness_records (id, owner_id, round_id, server_seed_hash, client_seeds, extracted_hex,
                                          extracted_decimal, calculated_multiplier, recorded_multiplier,
                                          hash_algorithm, verification_status, verification_details, created_at)
            VALUES ('fair-a', 'owner-a', 'uuid-c', 'hash-a', '["client-seed"]', 'abc123', 12345, 2.0, 2.0,
                    'SHA-256', 'VERIFIED', '{"notes":"matches"}', '2026-12-11T10:02:03+00:00'),
                   ('fair-b', 'owner-a', 'uuid-a', NULL, '[]', NULL, NULL, NULL, NULL,
                    NULL, 'FAILED', '{}', '2026-12-11T10:00:02+00:00')
        """))
        connection.execute(text("""
            INSERT INTO monitoring_events (id, event_type, round_id, source_type, received_at)
            VALUES ('event-a', 'round_received', 'uuid-c', 'authorized_live', '2026-12-11T10:02:02+00:00')
        """))
    return Session(engine)


def test_overview_queries_supabase_column_names_and_uuid_relations():
    db = _live_schema_session()
    try:
        result = overview(db)
        assert result["total_rounds"] == 3
        assert result["latest_round"] == {
            "round_id": "round-c",
            "multiplier": 10.0,
            "status": "completed",
            "timestamp": "2026-12-11T10:02:01+00:00",
            "source": "authorized_live",
        }
        assert result["average_multiplier"] == 4.6667
        assert result["simulation_net_last_20"] == 4.25
        assert (result["fairness_verified"], result["fairness_total"]) == (1, 2)
        assert result["recent_events"] == [{
            "id": "event-a",
            "event_type": "round_received",
            "round_id": "round-c",
            "source": "authorized_live",
            "created_at": "2026-12-11T10:02:02+00:00",
        }]
    finally:
        db.close()


def test_distribution_and_round_list_use_live_round_columns():
    db = _live_schema_session()
    try:
        assert distribution(db) == {
            "total": 3,
            "buckets": [
                {"bucket": "1.00-1.49", "count": 0},
                {"bucket": "1.50-1.99", "count": 1},
                {"bucket": "2.00-2.99", "count": 1},
                {"bucket": "3.00-4.99", "count": 0},
                {"bucket": "5.00-9.99", "count": 0},
                {"bucket": "10.00+", "count": 1},
            ],
        }
        response = Response()
        rows = list_rounds(
            response=response,
            limit=10,
            offset=0,
            source=None,
            search="ROUND_",
            min_multiplier=None,
            max_multiplier=None,
            start_at=None,
            end_at=None,
            sort="newest",
            db=db,
        )
        assert rows == []
        assert response.headers["X-Total-Count"] == "0"

        response = Response()
        rows = list_rounds(
            response=response,
            limit=10,
            offset=0,
            source="authorized_live",
            search="ROUND",
            min_multiplier=2,
            max_multiplier=None,
            start_at=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
            end_at=None,
            sort="newest",
            db=db,
        )
        assert [row["round_id"] for row in rows] == ["round-c", "round-b"]
        assert all(isinstance(row["id"], str) for row in rows)
        assert response.headers["X-Total-Count"] == "2"
    finally:
        db.close()


def test_fairness_and_session_lists_translate_live_columns():
    db = _live_schema_session()
    try:
        records = list_records(limit=10, db=db, user={"user_id": "owner-a"})
        assert records[0]["round_id"] == "uuid-c"
        assert records[0]["algorithm"] == "SHA-256"
        assert records[0]["client_seeds"] == ["client-seed"]
        assert records[0]["verification_notes"] == '{"notes": "matches"}'

        sessions = list_sessions(limit=10, db=db, user={"user_id": "owner-a"})
        assert sessions[0]["strategy_name"] == "Simulation"
        assert sessions[0]["rounds_simulated"] == 3
        assert sessions[0]["summary"] == {"net_result": -1.0, "roi_percent": -1.0, "max_drawdown": 0.0}
        assert sessions[1]["strategy_name"] == "sample-strategy"
        assert sessions[1]["summary"] == {"net_result": 5.25, "roi_percent": 5.25, "max_drawdown": 0.0}
    finally:
        db.close()


def test_historical_import_uses_operator_rpc_and_preserves_provenance(monkeypatch):
    import app.api.routes.rounds as round_routes

    captured = {}
    class Client:
        def __init__(self, token):
            assert token == "verified-jwt"
        def rpc(self, function, payload):
            captured["function"] = function
            captured["payload"] = payload
            return {"imported": 1, "created": 1, "duplicates": 0, "source_type": "historical_import"}

    monkeypatch.setattr(round_routes, "SupabaseUserClient", Client)
    db = _live_schema_session()
    try:
        result = import_rounds(
            [RoundCreate(round_id="archive-001", multiplier=2.4, status="completed")],
            db=db,
            user={"auth_provider": "supabase", "role": "operator", "access_token": "verified-jwt"},
        )
        assert result["source_type"] == "historical_import"
        assert captured["function"] == "import_historical_rounds"
        imported = captured["payload"]["p_rounds"][0]
        assert imported["external_round_id"] == "archive-001"
        assert imported["crash_multiplier"] == 2.4
        assert "source_type" not in imported
    finally:
        db.close()


def test_historical_import_rejects_non_operator_roles(monkeypatch):
    import app.api.routes.rounds as round_routes
    from fastapi import HTTPException
    import pytest

    monkeypatch.setattr(round_routes, "SupabaseUserClient", lambda *_args, **_kwargs: pytest.fail("RPC must not run"))
    db = _live_schema_session()
    try:
        with pytest.raises(HTTPException) as error:
            import_rounds(
                [RoundCreate(round_id="archive-001", multiplier=2.4)],
                db=db,
                user={"auth_provider": "supabase", "role": "user", "access_token": "verified-jwt"},
            )
        assert error.value.status_code == 403
    finally:
        db.close()


def test_supabase_simulation_save_uses_user_jwt_rpc(monkeypatch):
    import app.api.routes.strategies as strategy_routes

    captured = {}
    class Client:
        def __init__(self, token):
            assert token == "verified-jwt"
        def rpc(self, function, payload):
            captured["function"] = function
            captured["payload"] = payload
            return "session-uuid"

    monkeypatch.setattr(strategy_routes, "SupabaseUserClient", Client)
    monkeypatch.setattr(strategy_routes, "get_user_risk_settings", lambda user: {
        "max_stake": 10, "max_session_exposure": 100, "max_session_loss": 25,
        "max_daily_loss": 50, "max_consecutive_losses": 5,
        "max_rounds_per_session": 100, "max_session_minutes": 60,
    })
    db = _live_schema_session()
    try:
        response = simulate(
            SimulationRequest(
                strategy={"name": "test", "base_stake": 1, "cashout_target": 1.5,
                           "max_rounds": 10, "stop_loss": 20, "max_exposure": 50},
                rounds=[1.1, 2.0],
                source="provided",
                starting_bankroll=20,
                save_session=True,
            ),
            db=db,
            user={"user_id": "owner-a", "access_token": "verified-jwt"},
        )
        assert response.session_id == "session-uuid"
        assert captured["function"] == "save_simulation"
        body = captured["payload"]["p_simulation"]
        assert body["session"]["metadata"]["source"] == "provided"
        assert len(body["bets"]) == response.summary.bets_placed
    finally:
        db.close()


def test_supabase_fairness_check_persists_only_safe_owner_scoped_evidence(monkeypatch):
    import hashlib
    import app.api.routes.fairness as fairness_routes

    captured = {}
    class Client:
        def __init__(self, token):
            assert token == "verified-jwt"
        def rpc(self, function, payload):
            captured["function"] = function
            captured["payload"] = payload
            return "fairness-uuid"

    monkeypatch.setattr(fairness_routes, "SupabaseUserClient", Client)
    seed = "revealed-seed-example"
    payload = FairnessVerifyRequest(
        round_id="round-c",
        server_seed=seed,
        server_seed_hash=hashlib.sha256(seed.encode()).hexdigest(),
        recorded_multiplier=10.0,
    )
    db = _live_schema_session()
    try:
        result = verify_fairness_route(
            payload,
            db=db,
            user={"user_id": "owner-a", "access_token": "verified-jwt"},
        )
        record = captured["payload"]["p_record"]
        assert captured["function"] == "record_fairness_check"
        assert record["round_id"] == "uuid-c"
        assert record["verification_status"] == "INSUFFICIENT_DATA"
        assert "server_seed" not in record
        assert result.calculated_multiplier is None
        assert result.matches_recorded is None
    finally:
        db.close()
