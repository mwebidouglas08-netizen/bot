
from __future__ import annotations

import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...config import get_settings
from ...database import get_db
from ...models.models import Strategy, SimulationSession, SimulationBet, PerformanceReport, Round, AuditLog
from ...schemas.common import SimulationRequest, SimulationResponse, SimulationSummary, SimulationBetOut
from ...security.auth import require_admin
from ...services.strategy_engine import simulate_strategy, generate_random_rounds
from ...services.risk_manager import RiskLimits

router = APIRouter()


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


@router.get("/strategies/presets")
def presets():
    return [
        {"name": "conservative-fixed", "description": "Low cashout, fixed stake", "config": {"name": "conservative-fixed", "base_stake": 1.0, "cashout_target": 1.5, "stop_loss": 20, "stop_win": 20, "max_rounds": 100}},
        {"name": "moderate-fixed", "description": "Moderate cashout, fixed stake", "config": {"name": "moderate-fixed", "base_stake": 1.0, "cashout_target": 2.0, "stop_loss": 30, "stop_win": 30, "max_rounds": 100}},
        {"name": "variable-cashout", "description": "Switches cashout target after losses", "config": {"name": "variable-cashout", "base_stake": 1.0, "cashout_target": 1.8, "use_variable_cashout": True, "variable_cashout_low": 1.35, "variable_cashout_high": 2.2, "stop_loss": 30, "stop_win": 40, "max_rounds": 150}},
    ]


@router.post("/strategies/simulate", response_model=SimulationResponse)
def simulate(payload: SimulationRequest, db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    settings = get_settings()
    limits = _risk_limits()

    multipliers: list[float] = []
    source_note = None
    if payload.source == "provided":
        if not payload.rounds:
            raise HTTPException(status_code=400, detail="rounds are required when source='provided'")
        multipliers = [float(x) for x in payload.rounds]
        source_note = "Used caller-provided multiplier sequence."
    elif payload.source == "stored":
        rows = db.query(Round).filter(Round.multiplier.isnot(None)).order_by(Round.timestamp.asc()).limit(payload.round_count).all()
        multipliers = [float(r.multiplier) for r in rows if r.multiplier is not None]
        source_note = f"Used {len(multipliers)} stored rounds from database."
        if not multipliers:
            # fall back to generated but make it explicit
            multipliers = generate_random_rounds(payload.round_count, seed=payload.seed)
            source_note = "No stored rounds found; used generated simulated rounds (explicitly labeled)."
    elif payload.source == "generated":
        multipliers = generate_random_rounds(payload.round_count, seed=payload.seed)
        source_note = "Used generated simulated rounds (not real operator data)."
    else:
        raise HTTPException(status_code=400, detail="Invalid source")

    result = simulate_strategy(
        multipliers=multipliers,
        strategy=payload.strategy.model_dump(),
        risk_limits=limits,
        starting_bankroll=payload.starting_bankroll,
        assumption_note=source_note,
    )

    session_id = None
    if payload.save_session:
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
        db.add(AuditLog(actor=user["username"], action="simulation_run", target=sess.strategy_name, detail_json=json.dumps({"session_id": sess.id, "bets": len(result["bets"])})))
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
        rows = db.execute(
            text(
                """
                SELECT CAST(s.id AS TEXT) AS id,
                       COALESCE(strategy.name, 'Simulation') AS strategy_name,
                       s.status,
                       s.total_bets AS rounds_simulated,
                       s.started_at AS created_at,
                       s.net_result,
                       s.initial_balance,
                       s.metadata
                FROM simulation_sessions AS s
                LEFT JOIN strategies AS strategy ON strategy.id = s.strategy_id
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
            sessions.append({
                "id": row["id"],
                "strategy_name": row["strategy_name"],
                "status": row["status"],
                "rounds_simulated": row["rounds_simulated"],
                "stop_reason": metadata.get("stop_reason") if isinstance(metadata, dict) else None,
                "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
                "summary": {
                    "net_result": net_result,
                    "roi_percent": (net_result / initial_balance * 100) if initial_balance > 0 else None,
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
def get_session(session_id: int, db: Session = Depends(get_db)):
    row = db.query(SimulationSession).filter(SimulationSession.id == session_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    bets = db.query(SimulationBet).filter(SimulationBet.session_id == session_id).order_by(SimulationBet.id.asc()).all()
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
