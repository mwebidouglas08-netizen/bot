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
        has_wins = "total_wins" in session_columns
        has_losses = "total_losses" in session_columns
        has_metadata = "metadata" in session_columns
        select = [
            "CAST(id AS TEXT) AS id",
            "net_result",
            "initial_balance" if "initial_balance" in session_columns else "NULL AS initial_balance",
            "total_bets" if "total_bets" in session_columns else "0 AS total_bets",
            "status" if "status" in session_columns else "'completed' AS status",
            "started_at" if "started_at" in session_columns else "NULL AS started_at",
            "total_wins" if has_wins else "NULL AS total_wins",
            "total_losses" if has_losses else "NULL AS total_losses",
            "metadata" if has_metadata else "'{}' AS metadata",
        ]
        sessions = db.execute(
            text(f"SELECT {', '.join(select)} FROM simulation_sessions ORDER BY started_at DESC, id DESC LIMIT 20")
        ).mappings().all()
        sim_net = sum(float(row["net_result"] or 0) for row in sessions)
        recent_simulations = []
        for row in sessions:
            metadata = row["metadata"] or {}
            if isinstance(metadata, str):
                try: metadata = json.loads(metadata)
                except ValueError: metadata = {}
            summary = metadata.get("summary", {}) if isinstance(metadata, dict) else {}
            net_result = float(row["net_result"] or 0)
            initial_balance = float(row["initial_balance"] or 0)
            roi = summary.get("roi_percent")
            if roi is None and initial_balance > 0:
                roi = round((net_result / initial_balance * 100), 4)
            recent_simulations.append({
                "id": row["id"],
                "strategy_name": (metadata.get("strategy_name") if isinstance(metadata, dict) else None) or "Simulation",
                "net_result": net_result,
                "roi_percent": roi,
                "bets_placed": row["total_bets"],
                "wins": row["total_wins"],
                "losses": row["total_losses"],
                "created_at": _as_iso(row["started_at"]),
                "status": row["status"],
            })
    else:
        sessions = db.execute(
            text("SELECT id, summary_json, strategy_name, rounds_simulated, created_at, status FROM simulation_sessions ORDER BY id DESC LIMIT 20")
        ).mappings().all()
        sim_net = 0.0
        recent_simulations = []
        for session in sessions:
            try:
                summary = json.loads(session["summary_json"]) if session["summary_json"] else {}
            except (TypeError, ValueError):
                summary = {}
            sim_net += float(summary.get("net_result", 0.0))
            recent_simulations.append({
                "id": session["id"],
                "strategy_name": session["strategy_name"],
                "net_result": summary.get("net_result"),
                "roi_percent": summary.get("roi_percent"),
                "bets_placed": summary.get("bets_placed"),
                "wins": summary.get("wins"),
                "losses": summary.get("losses"),
                "created_at": _as_iso(session["created_at"]),
                "status": session["status"],
            })

    fairness_verified = db.execute(
        text("SELECT count(*) FROM fairness_records WHERE verification_status = 'VERIFIED'")
    ).scalar_one()
    fairness_total = db.execute(text("SELECT count(*) FROM fairness_records")).scalar_one()
    fairness_pending = db.execute(
        text("SELECT count(*) FROM fairness_records WHERE verification_status = 'INSUFFICIENT_DATA'")
    ).scalar_one()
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
        "fairness_pending": fairness_pending,
        "recent_simulations": recent_simulations,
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
