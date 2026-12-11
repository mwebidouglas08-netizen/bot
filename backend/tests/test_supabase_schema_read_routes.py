from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from starlette.responses import Response

from app.api.routes.analytics import distribution, overview
from app.api.routes.fairness import list_records
from app.api.routes.rounds import list_rounds
from app.api.routes.strategies import list_sessions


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
                strategy_id TEXT,
                net_result NUMERIC,
                initial_balance NUMERIC,
                total_bets INTEGER,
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
            INSERT INTO simulation_sessions (id, strategy_id, net_result, initial_balance, total_bets, status, started_at, metadata)
            VALUES ('session-a', 'strategy-a', 5.25, 100, 7, 'completed', '2026-12-11T10:01:00+00:00', '{"stop_reason":"completed"}'),
                   ('session-b', NULL, -1.0, 100, 3, 'completed', '2026-12-11T10:02:00+00:00', '{}')
        """))
        connection.execute(text("""
            INSERT INTO fairness_records (id, round_id, server_seed_hash, client_seeds, extracted_hex,
                                          extracted_decimal, calculated_multiplier, recorded_multiplier,
                                          hash_algorithm, verification_status, verification_details, created_at)
            VALUES ('fair-a', 'uuid-c', 'hash-a', '["client-seed"]', 'abc123', 12345, 2.0, 2.0,
                    'SHA-256', 'VERIFIED', '{"notes":"matches"}', '2026-12-11T10:02:03+00:00'),
                   ('fair-b', 'uuid-a', NULL, '[]', NULL, NULL, NULL, NULL,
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
        records = list_records(limit=10, db=db)
        assert records[0]["round_id"] == "round-c"
        assert records[0]["algorithm"] == "SHA-256"
        assert records[0]["client_seeds"] == ["client-seed"]
        assert records[0]["verification_notes"] == '{"notes": "matches"}'

        sessions = list_sessions(limit=10, db=db)
        assert sessions[0]["strategy_name"] == "Simulation"
        assert sessions[0]["rounds_simulated"] == 3
        assert sessions[0]["summary"] == {"net_result": -1.0, "roi_percent": -1.0}
        assert sessions[1]["strategy_name"] == "sample-strategy"
        assert sessions[1]["summary"] == {"net_result": 5.25, "roi_percent": 5.25}
    finally:
        db.close()
