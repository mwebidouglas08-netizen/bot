from __future__ import annotations

import json
from decimal import Decimal, ROUND_DOWN
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...config import get_settings
from ...database import get_db
from ...models.models import SimulationSession, SimulationBet, PerformanceReport, AuditLog
from ...schemas.common import SimulationRequest, SimulationResponse, SimulationSummary, SimulationBetOut
from ...security.auth import require_admin
from ...services.round_schema import resolve_round_read_columns
from ...services.strategy_engine import simulate_strategy
from ...services.risk_manager import RiskLimits

router = APIRouter()


def _q(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def _risk_limits() -> RiskLimits:
    s = get_settings()
    return RiskLimits(
        max_stake=s.max_stake,
        max_session_exposure=s.max_session_exposure,
        max_session_loss=s.max_session_loss,
        max_daily_loss=s.max_daily_loss,
        max_consecutive_losses=s.max_consecutive_losses,
        max_rounds_per_session=s.max_rounds_per_session,
        max_session_minutes=s.max_session_minutes,
    )


def _table_columns(db: Session, table: str) -> set[str]:
    return {column["name"] for column in inspect(db.get_bind()).get_columns(table)}


def _load_stored_rounds(db: Session, limit: int, source_filter: Optional[str]) -> list[dict[str, Any]]:
    columns = resolve_round_read_columns(db)
    params: dict[str, Any] = {"limit": limit}
    where = [f"{columns.multiplier} IS NOT NULL"]
    if source_filter:
        where.append(f"{columns.source} = :source")
        params["source"] = source_filter
    rows = db.execute(
        text(
            f"""
            SELECT CAST(id AS TEXT) AS id,
                   {columns.round_id} AS round_id,
                   {columns.multiplier} AS multiplier,
                   {columns.timestamp} AS timestamp,
                   {columns.source} AS source
            FROM rounds
            WHERE {' AND '.join(where)}
            ORDER BY {columns.timestamp} ASC NULLS LAST, id ASC
            LIMIT :limit
            """
        ),
        params,
    ).mappings().all()
    return [dict(row) for row in rows]


@router.get("/strategies/presets")
def presets():
    return [
        {"name": "conservative-fixed", "description": "Low cashout, fixed stake", "config": {"name": "conservative-fixed", "base_stake": 1.0, "cashout_target": 1.5, "stop_loss": 20, "stop_win": 20, "max_rounds": 100}},
        {"name": "moderate-fixed", "description": "Moderate cashout, fixed stake", "config": {"name": "moderate-fixed", "base_stake": 1.0, "cashout_target": 2.0, "stop_loss": 30, "stop_win": 30, "max_rounds": 100}},
        {"name": "variable-cashout", "description": "Switches cashout target after losses", "config": {"name": "variable-cashout", "base_stake": 1.0, "cashout_target": 1.8, "use_variable_cashout": True, "variable_cashout_low": 1.35, "variable_cashout_high": 2.2, "stop_loss": 30, "stop_win": 40, "max_rounds": 150}},
    ]


@router.post("/strategies/simulate", response_model=SimulationResponse)
def simulate(payload: SimulationRequest, db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    limits = _risk_limits()

    multipliers: list[float] = []
    source_note = None
    dataset = {"source": payload.source, "round_count_requested": payload.round_count, "source_filter": payload.source_filter}
    if payload.source == "provided":
        if not payload.rounds:
            raise HTTPException(status_code=400, detail="rounds are required when source='provided'")
        multipliers = [float(x) for x in payload.rounds]
        source_note = f"Used {len(multipliers)} caller-provided historical multipliers."
        dataset["row_count"] = len(multipliers)
    elif payload.source == "stored":
        rows = _load_stored_rounds(db, payload.round_count, payload.source_filter)
        multipliers = [float(row["multiplier"]) for row in rows if row["multiplier"] is not None]
        if not multipliers:
            raise HTTPException(status_code=400, detail="No stored historical rounds are available for simulation. Import genuine historical rounds first.")
        source_note = f"Used {len(multipliers)} stored rounds from database" + (f" (source={payload.source_filter})" if payload.source_filter else "") + "."
        dataset.update({
            "row_count": len(multipliers),
            "first_round_id": rows[0]["round_id"] if rows else None,
            "last_round_id": rows[-1]["round_id"] if rows else None,
            "first_timestamp": rows[0]["timestamp"].isoformat() if rows and hasattr(rows[0]["timestamp"], "isoformat") else rows[0]["timestamp"] if rows else None,
            "last_timestamp": rows[-1]["timestamp"].isoformat() if rows and hasattr(rows[-1]["timestamp"], "isoformat") else rows[-1]["timestamp"] if rows else None,
            "round_ids_hash": __import__("hashlib").sha256(",".join(str(r["round_id"]) for r in rows).encode()).hexdigest(),
        })
    else:
        raise HTTPException(status_code=400, detail="Invalid source. Use 'stored' or 'provided'.")

    result = simulate_strategy(
        multipliers=multipliers,
        strategy=payload.strategy.model_dump(),
        risk_limits=limits,
        starting_bankroll=payload.starting_bankroll,
        assumption_note=source_note,
    )
    result["summary"]["dataset"] = dataset

    session_id = None
    if payload.save_session:
        summary = result["summary"]
        session_columns = _table_columns(db, "simulation_sessions")
        if "net_result" in session_columns:
            # Supabase-shaped schema
            strategy_id = None
            db.execute(text("SELECT 1"))  # ensure connection
            # best-effort strategy record
            strat_cols = _table_columns(db, "strategies")
            if "user_id" in strat_cols:
                # Cannot insert without user_id; skip strategy FK and store name in metadata.
                strategy_id = None
            insert = text(
                """
                INSERT INTO simulation_sessions
                (user_id, strategy_id, initial_balance, final_balance, total_bets, total_wins, total_losses, net_result, maximum_drawdown, status, started_at, completed_at, metadata)
                VALUES (:user_id, :strategy_id, :initial_balance, :final_balance, :total_bets, :total_wins, :total_losses, :net_result, :maximum_drawdown, :status, now(), now(), CAST(:metadata AS jsonb))
                RETURNING CAST(id AS TEXT) AS id
                """
            )
            row = db.execute(insert, {
                "user_id": user.get("id") or user.get("user_id"),
                "strategy_id": strategy_id,
                "initial_balance": _q(payload.starting_bankroll),
                "final_balance": _q(summary["ending_bankroll"]),
                "total_bets": int(summary["bets_placed"]),
                "total_wins": int(summary["wins"]),
                "total_losses": int(summary["losses"]),
                "net_result": _q(summary["net_result"]),
                "maximum_drawdown": _q(summary["max_drawdown"]),
                "status": "completed",
                "metadata": json.dumps({
                    "strategy_name": summary["strategy_name"],
                    "config": payload.model_dump(mode="json"),
                    "summary": summary,
                    "dataset": dataset,
                    "stop_reason": summary["stop_reason"],
                }, default=str),
            }).mappings().first()
            session_id = row["id"] if row else None
            bet_cols = _table_columns(db, "simulation_bets")
            if session_id and "simulated_stake" in bet_cols:
                for b in result["bets"]:
                    db.execute(text(
                        """
                        INSERT INTO simulation_bets (session_id, round_id, simulated_stake, cashout_multiplier, simulated_result, outcome)
                        VALUES (CAST(:session_id AS uuid), NULL, :stake, :cashout_target, :profit, :outcome)
                        """
                    ), {
                        "session_id": session_id,
                        "stake": _q(b["stake"]),
                        "cashout_target": _q(b["cashout_target"]),
                        "profit": _q(b["profit"]),
                        "outcome": "win" if b["cashed_out"] else "loss",
                    })
            db.add(AuditLog(actor=user.get("username", "admin"), action="simulation_run", target=summary["strategy_name"], detail_json=json.dumps({"session_id": session_id, "bets": len(result["bets"]), "source": payload.source})))
            db.commit()
        else:
            sess = SimulationSession(
                strategy_name=result["summary"]["strategy_name"],
                status="completed",
                rounds_simulated=result["summary"]["rounds_simulated"],
                config_json=json.dumps(payload.model_dump(), default=str),
                summary_json=json.dumps(result["summary"], default=str),
                stop_reason=result["summary"]["stop_reason"],
            )
            db.add(sess)
            db.flush()
            for b in result["bets"]:
                db.add(SimulationBet(
                    session_id=sess.id,
                    round_id=b["round_id"],
                    stake=b["stake"],
                    cashout_target=b["cashout_target"],
                    actual_multiplier=b["actual_multiplier"],
                    cashed_out=b["cashed_out"],
                    payout=b["payout"],
                    profit=b["profit"],
                    bankroll_after=b["bankroll_after"],
                ))
            db.add(PerformanceReport(session_id=sess.id, report_type="simulation", payload_json=json.dumps(result["summary"], default=str)))
            db.add(AuditLog(actor=user.get("username", "admin"), action="simulation_run", target=sess.strategy_name, detail_json=json.dumps({"session_id": sess.id, "bets": len(result["bets"]), "source": payload.source})))
            db.commit()
            db.refresh(sess)
            session_id = sess.id

    return SimulationResponse(
        session_id=session_id,
        summary=SimulationSummary(**result["summary"]),
        bets=[SimulationBetOut(**b) for b in result["bets"]],
    )


@router.get("/strategies/sessions")
def list_sessions(limit: int = 50, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 500))
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("simulation_sessions")}
    if "net_result" in columns:
        has_metadata = "metadata" in columns
        has_strategy_id = "strategy_id" in columns
        has_strategy_table = "strategies" in inspect(db.get_bind()).get_table_names()
        strategy_name_expr = "strategy.name AS strategy_name_joined" if (has_strategy_id and has_strategy_table) else "NULL AS strategy_name_joined"
        join_clause = "LEFT JOIN strategies AS strategy ON strategy.id = s.strategy_id" if (has_strategy_id and has_strategy_table) else ""
        metadata_expr = "s.metadata" if has_metadata else "'{}' AS metadata"
        rows = db.execute(
            text(
                f"""
                SELECT CAST(s.id AS TEXT) AS id,
                       {strategy_name_expr},
                       s.status,
                       s.total_bets AS rounds_simulated,
                       s.started_at AS created_at,
                       s.net_result,
                       s.initial_balance,
                       {metadata_expr}
                FROM simulation_sessions AS s
                {join_clause}
                ORDER BY s.started_at DESC, s.id DESC
                LIMIT :limit
                """
            ),
            {"limit": limit},
        ).mappings()
        sessions = []
        for row in rows:
            net_result = float(row["net_result"] or 0)
            initial_balance = float(row["initial_balance"] or 0)
            metadata = row["metadata"] or {}
            if isinstance(metadata, str):
                try:
                    metadata = json.loads(metadata)
                except ValueError:
                    metadata = {}
            summary = metadata.get("summary", {}) if isinstance(metadata, dict) else {}
            strategy_name = (metadata.get("strategy_name") if isinstance(metadata, dict) else None) or row.get("strategy_name_joined") or "Simulation"
            sessions.append({
                "id": row["id"],
                "strategy_name": strategy_name,
                "status": row["status"],
                "rounds_simulated": row["rounds_simulated"],
                "stop_reason": (metadata.get("stop_reason") if isinstance(metadata, dict) else None) or summary.get("stop_reason"),
                "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
                "summary": {
                    "net_result": net_result,
                    "roi_percent": (net_result / initial_balance * 100) if initial_balance > 0 else summary.get("roi_percent"),
                    **({k: summary[k] for k in ("wins","losses","max_drawdown","total_exposure","ending_bankroll") if k in summary}),
                },
            })
        return sessions

    rows = db.query(SimulationSession).order_by(SimulationSession.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "strategy_name": r.strategy_name,
            "status": r.status,
            "rounds_simulated": r.rounds_simulated,
            "stop_reason": r.stop_reason,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "summary": json.loads(r.summary_json) if r.summary_json else {},
        }
        for r in rows
    ]


@router.get("/strategies/sessions/{session_id}")
def get_session(session_id: str, db: Session = Depends(get_db)):
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("simulation_sessions")}
    if "net_result" in columns:
        row = db.execute(text(
            """
            SELECT CAST(s.id AS TEXT) AS id, s.status, s.total_bets AS rounds_simulated, s.started_at, s.completed_at,
                   s.initial_balance, s.final_balance, s.net_result, s.maximum_drawdown, s.metadata
            FROM simulation_sessions s WHERE CAST(s.id AS TEXT)=:id LIMIT 1
            """
        ), {"id": str(session_id)}).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Session not found")
        metadata = row["metadata"] or {}
        if isinstance(metadata, str):
            try: metadata = json.loads(metadata)
            except ValueError: metadata = {}
        summary = metadata.get("summary") or {
            "net_result": float(row["net_result"] or 0),
            "ending_bankroll": float(row["final_balance"] or 0),
            "max_drawdown": float(row["maximum_drawdown"] or 0),
            "rounds_simulated": row["rounds_simulated"],
        }
        bets = db.execute(text(
            """
            SELECT CAST(id AS TEXT) AS id, simulated_stake, cashout_multiplier, simulated_result, outcome, created_at
            FROM simulation_bets WHERE CAST(session_id AS TEXT)=:id ORDER BY created_at ASC, id ASC
            """
        ), {"id": str(session_id)}).mappings().all()
        return {
            "id": row["id"],
            "strategy_name": metadata.get("strategy_name", "Simulation"),
            "status": row["status"],
            "rounds_simulated": row["rounds_simulated"],
            "stop_reason": metadata.get("stop_reason") or summary.get("stop_reason"),
            "config": metadata.get("config", {}),
            "summary": summary,
            "bets": [
                {
                    "round_id": str(i + 1),
                    "stake": float(b["simulated_stake"] or 0),
                    "cashout_target": float(b["cashout_multiplier"] or 0),
                    "actual_multiplier": None,
                    "cashed_out": b["outcome"] == "win",
                    "payout": float(b["simulated_stake"] or 0) + float(b["simulated_result"] or 0) if b["outcome"] == "win" else 0.0,
                    "profit": float(b["simulated_result"] or 0),
                    "bankroll_after": None,
                }
                for i, b in enumerate(bets)
            ],
        }

    try:
        sid = int(session_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Session not found")
    row = db.query(SimulationSession).filter(SimulationSession.id == sid).first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    bets = db.query(SimulationBet).filter(SimulationBet.session_id == sid).order_by(SimulationBet.id.asc()).all()
    return {
        "id": row.id,
        "strategy_name": row.strategy_name,
        "status": row.status,
        "rounds_simulated": row.rounds_simulated,
        "stop_reason": row.stop_reason,
        "config": json.loads(row.config_json) if row.config_json else {},
        "summary": json.loads(row.summary_json) if row.summary_json else {},
        "bets": [
            {
                "round_id": b.round_id,
                "stake": b.stake,
                "cashout_target": b.cashout_target,
                "actual_multiplier": b.actual_multiplier,
                "cashed_out": b.cashed_out,
                "payout": b.payout,
                "profit": b.profit,
                "bankroll_after": b.bankroll_after,
            }
            for b in bets
        ],
    }
