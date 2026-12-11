from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...database import get_db
from ...services.round_schema import resolve_round_read_columns

router = APIRouter()


def _round_values(db: Session, limit: int) -> list[dict[str, Any]]:
    columns = resolve_round_read_columns(db)
    rows = db.execute(
        text(
            f"""
            SELECT {columns.round_id} AS round_id,
                   {columns.multiplier} AS multiplier,
                   {columns.status} AS status,
                   {columns.timestamp} AS timestamp,
                   {columns.source} AS source
            FROM rounds
            ORDER BY {columns.timestamp} DESC NULLS LAST, id DESC
            LIMIT :limit
            """
        ),
        {"limit": limit},
    ).mappings()
    return [dict(row) for row in rows]


def _as_float(value: Any) -> float | None:
    return float(value) if value is not None else None


def _as_iso(value: Any) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _table_columns(db: Session, table: str) -> set[str]:
    return {column["name"] for column in inspect(db.get_bind()).get_columns(table)}


@router.get("/analytics/overview")
def overview(db: Session = Depends(get_db)):
    # The deployed Supabase schema uses domain-specific column names and UUIDs;
    # querying the legacy ORM models here generated SQL for nonexistent columns.
    rounds = _round_values(db, 500)
    total = db.execute(text("SELECT count(*) FROM rounds")).scalar_one()
    latest = rounds[0] if rounds else None
    multipliers = [float(row["multiplier"]) for row in rounds if row["multiplier"] is not None]
    avg = sum(multipliers) / len(multipliers) if multipliers else None
    max_m = max(multipliers) if multipliers else None
    min_m = min(multipliers) if multipliers else None
    under_2 = sum(1 for multiplier in multipliers if multiplier < 2.0)
    over_10 = sum(1 for multiplier in multipliers if multiplier >= 10.0)

    session_columns = _table_columns(db, "simulation_sessions")
    if "net_result" in session_columns:
        sessions = db.execute(
            text("SELECT net_result FROM simulation_sessions ORDER BY started_at DESC, id DESC LIMIT 20")
        ).mappings()
        sim_net = sum(float(row["net_result"] or 0) for row in sessions)
    else:
        sessions = db.execute(
            text("SELECT summary_json FROM simulation_sessions ORDER BY id DESC LIMIT 20")
        ).mappings()
        sim_net = 0.0
        for session in sessions:
            try:
                summary = json.loads(session["summary_json"]) if session["summary_json"] else {}
                sim_net += float(summary.get("net_result", 0.0))
            except (TypeError, ValueError):
                continue

    fairness_verified = db.execute(
        text("SELECT count(*) FROM fairness_records WHERE verification_status = 'VERIFIED'")
    ).scalar_one()
    fairness_total = db.execute(text("SELECT count(*) FROM fairness_records")).scalar_one()
    event_columns = _table_columns(db, "monitoring_events")
    if "received_at" in event_columns:
        recent_events = db.execute(
            text(
                """
                SELECT CAST(e.id AS TEXT) AS id,
                       e.event_type,
                       r.external_round_id AS round_id,
                       e.source_type AS source,
                       e.received_at AS created_at
                FROM monitoring_events AS e
                LEFT JOIN rounds AS r ON r.id = e.round_id
                ORDER BY e.received_at DESC, e.id DESC
                LIMIT 10
                """
            )
        ).mappings()
    else:
        recent_events = db.execute(
            text(
                """
                SELECT CAST(id AS TEXT) AS id, event_type, round_id, source, created_at
                FROM monitoring_events
                ORDER BY id DESC
                LIMIT 10
                """
            )
        ).mappings()

    return {
        "total_rounds": total,
        "latest_round": {
            "round_id": latest["round_id"],
            "multiplier": _as_float(latest["multiplier"]),
            "status": latest["status"],
            "timestamp": _as_iso(latest["timestamp"]),
            "source": latest["source"],
        } if latest else None,
        "average_multiplier": round(avg, 4) if avg is not None else None,
        "max_multiplier": max_m,
        "min_multiplier": min_m,
        "under_2_rate": (under_2 / len(multipliers)) if multipliers else None,
        "over_10_rate": (over_10 / len(multipliers)) if multipliers else None,
        "recent_multipliers": [_as_float(row["multiplier"]) for row in rounds[:50] if row["multiplier"] is not None],
        "simulation_net_last_20": round(sim_net, 2),
        "fairness_verified": fairness_verified,
        "fairness_total": fairness_total,
        "recent_events": [
            {
                "id": event["id"],
                "event_type": event["event_type"],
                "round_id": event["round_id"],
                "source": event["source"],
                "created_at": _as_iso(event["created_at"]),
            }
            for event in recent_events
        ],
    }


@router.get("/analytics/distribution")
def distribution(db: Session = Depends(get_db)):
    columns = resolve_round_read_columns(db)
    rows = db.execute(
        text(
            f"""
            SELECT {columns.multiplier} AS multiplier
            FROM rounds
            WHERE {columns.multiplier} IS NOT NULL
            ORDER BY {columns.timestamp} DESC NULLS LAST, id DESC
            LIMIT 2000
            """
        )
    ).mappings()
    buckets = Counter()
    for row in rows:
        multiplier = float(row["multiplier"])
        if multiplier < 1.5:
            bucket = "1.00-1.49"
        elif multiplier < 2.0:
            bucket = "1.50-1.99"
        elif multiplier < 3.0:
            bucket = "2.00-2.99"
        elif multiplier < 5.0:
            bucket = "3.00-4.99"
        elif multiplier < 10.0:
            bucket = "5.00-9.99"
        else:
            bucket = "10.00+"
        buckets[bucket] += 1
    order = ["1.00-1.49", "1.50-1.99", "2.00-2.99", "3.00-4.99", "5.00-9.99", "10.00+"]
    return {"total": sum(buckets.values()), "buckets": [{"bucket": key, "count": buckets.get(key, 0)} for key in order]}
