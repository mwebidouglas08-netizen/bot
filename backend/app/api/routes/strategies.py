from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import AuditLog, PerformanceReport, Round, SimulationBet, SimulationSession
from ...schemas.common import SimulationBetOut, SimulationRequest, SimulationResponse, SimulationSummary
from ...security.auth import get_authenticated_user_context, get_current_user
from ...services.supabase_client import SupabaseUserClient
from ...services.user_risk_settings import get_user_risk_settings
from ...services.risk_manager import RiskLimits
from ...services.round_schema import resolve_round_read_columns
from ...services.strategy_engine import generate_random_rounds, simulate_strategy

router = APIRouter()


def _risk_limits(user: dict) -> RiskLimits:
    values = get_user_risk_settings(user)
    return RiskLimits(
        max_stake=values["max_stake"],
        max_session_exposure=values["max_session_exposure"],
        max_session_loss=values["max_session_loss"],
        max_daily_loss=values["max_daily_loss"],
        max_consecutive_losses=values["max_consecutive_losses"],
        max_rounds_per_session=values["max_rounds_per_session"],
        max_session_minutes=values["max_session_minutes"],
    )


def _table_columns(db: Session, table: str) -> set[str]:
    return {column["name"] for column in inspect(db.get_bind()).get_columns(table)}


def _is_supabase_schema(db: Session) -> bool:
    columns = _table_columns(db, "simulation_sessions")
    return {"user_id", "net_result", "metadata"}.issubset(columns)


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


@router.get("/strategies/presets")
def presets():
    return [
        {"name": "conservative-fixed", "description": "Low cashout, fixed stake", "config": {"name": "conservative-fixed", "base_stake": 1.0, "cashout_target": 1.5, "stop_loss": 20, "stop_win": 20, "max_rounds": 100}},
        {"name": "moderate-fixed", "description": "Moderate cashout, fixed stake", "config": {"name": "moderate-fixed", "base_stake": 1.0, "cashout_target": 2.0, "stop_loss": 30, "stop_win": 30, "max_rounds": 100}},
        {"name": "variable-cashout", "description": "Switches cashout target after losses", "config": {"name": "variable-cashout", "base_stake": 1.0, "cashout_target": 1.8, "use_variable_cashout": True, "variable_cashout_low": 1.35, "variable_cashout_high": 2.2, "stop_loss": 30, "stop_win": 40, "max_rounds": 150}},
    ]


@router.post("/strategies/simulate", response_model=SimulationResponse)
def simulate(payload: SimulationRequest, db: Session = Depends(get_db), user: dict = Depends(get_authenticated_user_context)):
    limits = _risk_limits(user)
    stored_rounds: list[dict[str, Any]] = []
    if payload.source == "provided":
        if not payload.rounds:
            raise HTTPException(status_code=400, detail="rounds are required when source='provided'")
        multipliers = [float(value) for value in payload.rounds]
        source_note = "Used caller-provided multiplier sequence; it is not represented as operator-verified history."
    elif payload.source == "stored":
        columns = resolve_round_read_columns(db)
        stored_rounds = [dict(row) for row in db.execute(
            text(
                f"""
                SELECT CAST(id AS TEXT) AS id,
                       {columns.round_id} AS round_id,
                       {columns.multiplier} AS multiplier,
                       {columns.timestamp} AS timestamp,
                       {columns.source} AS source
                FROM rounds
                WHERE {columns.multiplier} IS NOT NULL
                ORDER BY {columns.timestamp} ASC NULLS FIRST, id ASC
                LIMIT :limit
                """
            ),
            {"limit": payload.round_count},
        ).mappings().all()]
        if not stored_rounds:
            raise HTTPException(status_code=409, detail="No historical rounds with multipliers are available. Import or ingest historical data, or explicitly choose generated simulation data.")
        multipliers = [float(row["multiplier"]) for row in stored_rounds]
        source_note = f"Used {len(multipliers)} stored rounds from the database; source provenance is preserved per round."
    elif payload.source == "generated":
        multipliers = generate_random_rounds(payload.round_count, seed=payload.seed)
        source_note = "Used reproducible generated simulated rounds; these are synthetic and are not operator data."
    else:
        raise HTTPException(status_code=400, detail="Invalid source")

    result = simulate_strategy(
        multipliers=multipliers,
        strategy=payload.strategy.model_dump(),
        risk_limits=limits,
        starting_bankroll=payload.starting_bankroll,
        assumption_note=source_note,
        round_ids=[str(row["round_id"]) for row in stored_rounds] if stored_rounds else None,
    )

    session_id: str | int | None = None
    if payload.save_session:
        if _is_supabase_schema(db):
            user_id = user.get("user_id")
            if not user_id:
                raise HTTPException(status_code=401, detail="A verified Supabase user is required to save a simulation.")
            now = datetime.now(timezone.utc).isoformat()
            summary = result["summary"]
            metadata = {
                "source": payload.source,
                "source_note": source_note,
                "strategy": payload.strategy.model_dump(),
                "summary": summary,
                "assumptions": summary.get("assumptions", []),
            }
            round_uuid_by_external_id = {str(row["round_id"]): row["id"] for row in stored_rounds}
            bets_payload = []
            for index, bet in enumerate(result["bets"]):
                source_round_id = str(bet["round_id"])
                actual = bet["actual_multiplier"]
                bets_payload.append({
                    "round_id": round_uuid_by_external_id.get(source_round_id),
                    "source_round_id": source_round_id if payload.source == "stored" else None,
                    "bet_index": index + 1,
                    "simulated_stake": bet["stake"],
                    "cashout_multiplier": bet["cashout_target"],
                    "simulated_result": actual,
                    "actual_multiplier": actual,
                    "outcome": "win" if bet["cashed_out"] else "loss",
                    "cashed_out": bet["cashed_out"],
                    "payout": bet["payout"],
                    "profit": bet["profit"],
                    "bankroll_after": bet["bankroll_after"],
                })
            try:
                saved_id = SupabaseUserClient(user["access_token"]).rpc(
                    "save_simulation",
                    {
                        "p_simulation": {
                            "session": {
                                "initial_balance": payload.starting_bankroll,
                                "final_balance": summary["ending_bankroll"],
                                "total_bets": summary["bets_placed"],
                                "total_wins": summary["wins"],
                                "total_losses": summary["losses"],
                                "net_result": summary["net_result"],
                                "maximum_drawdown": summary["max_drawdown"],
                                "status": "completed",
                                "started_at": now,
                                "completed_at": now,
                                "metadata": metadata,
                            },
                            "bets": bets_payload,
                        }
                    },
                )
                if isinstance(saved_id, list):
                    saved_id = saved_id[0] if saved_id else None
                if isinstance(saved_id, dict):
                    saved_id = saved_id.get("save_simulation") or saved_id.get("id")
                if not isinstance(saved_id, str) or not saved_id:
                    raise RuntimeError("Supabase did not return the saved simulation identifier")
                session_id = saved_id
            except Exception as exc:
                raise HTTPException(status_code=502, detail="Simulation could not be saved to the authenticated Supabase account.") from exc
        else:
            # Isolated local/legacy compatibility path; production Supabase writes
            # use the existing normalized schema above, not the legacy ORM tables.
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
            for bet in result["bets"]:
                db.add(SimulationBet(
                    session_id=sess.id,
                    round_id=bet["round_id"],
                    stake=bet["stake"],
                    cashout_target=bet["cashout_target"],
                    actual_multiplier=bet["actual_multiplier"],
                    cashed_out=bet["cashed_out"],
                    payout=bet["payout"],
                    profit=bet["profit"],
                    bankroll_after=bet["bankroll_after"],
                ))
            db.add(PerformanceReport(session_id=sess.id, report_type="simulation", payload_json=json.dumps(result["summary"], default=str)))
            db.add(AuditLog(actor=user.get("username", "user"), action="simulation_run", target=sess.strategy_name, detail_json=json.dumps({"session_id": sess.id, "bets": len(result["bets"])})))
            db.commit()
            db.refresh(sess)
            session_id = sess.id

    return SimulationResponse(
        session_id=session_id,
        summary=SimulationSummary(**result["summary"]),
        bets=[SimulationBetOut(**bet) for bet in result["bets"]],
    )


@router.get("/strategies/sessions")
def list_sessions(limit: int = 50, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    limit = max(1, min(limit, 500))
    if user.get("auth_provider") == "supabase":
        user_id = user.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="A verified Supabase user is required to list simulations.")
        try:
            rows = SupabaseUserClient(user["access_token"]).select(
                "simulation_sessions",
                {"user_id": f"eq.{user_id}", "order": "started_at.desc", "limit": str(limit)},
                columns="id,status,total_bets,started_at,initial_balance,net_result,maximum_drawdown,metadata,strategy_id",
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Simulation history could not be loaded under the current account.") from exc
        sessions = []
        for row in rows:
            metadata = _json_object(row.get("metadata"))
            summary = metadata.get("summary") if isinstance(metadata.get("summary"), dict) else {}
            net = float(row.get("net_result") or 0)
            initial = float(row.get("initial_balance") or 0)
            sessions.append({
                "id": str(row["id"]),
                "strategy_name": (metadata.get("strategy") or {}).get("name", "Simulation"),
                "status": row.get("status"),
                "rounds_simulated": summary.get("rounds_simulated", row.get("total_bets")),
                "stop_reason": summary.get("stop_reason"),
                "source": metadata.get("source"),
                "source_note": metadata.get("source_note"),
                "created_at": row.get("started_at"),
                "summary": summary or {
                    "net_result": net,
                    "roi_percent": net / initial * 100 if initial > 0 else None,
                    "max_drawdown": float(row.get("maximum_drawdown") or 0),
                },
            })
        return sessions
    if _is_supabase_schema(db):
        user_id = user.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="A verified Supabase user is required to list simulations.")
        rows = db.execute(
            text(
                """
                SELECT CAST(s.id AS TEXT) AS id, s.status, s.total_bets, s.started_at,
                       s.initial_balance, s.net_result, s.maximum_drawdown, s.metadata,
                       strategy.name AS persisted_strategy_name
                FROM simulation_sessions AS s
                LEFT JOIN strategies AS strategy ON strategy.id = s.strategy_id
                WHERE s.user_id = :user_id
                ORDER BY s.started_at DESC, s.id DESC
                LIMIT :limit
                """
            ),
            {"user_id": user_id, "limit": limit},
        ).mappings()
        sessions = []
        for row in rows:
            metadata = _json_object(row["metadata"])
            summary = metadata.get("summary") if isinstance(metadata.get("summary"), dict) else {}
            net = float(row["net_result"] or 0)
            initial = float(row["initial_balance"] or 0)
            sessions.append({
                "id": row["id"],
                "strategy_name": row["persisted_strategy_name"] or (metadata.get("strategy") or {}).get("name", "Simulation"),
                "status": row["status"],
                "rounds_simulated": summary.get("rounds_simulated", row["total_bets"]),
                "stop_reason": summary.get("stop_reason"),
                "source": metadata.get("source"),
                "source_note": metadata.get("source_note"),
                "created_at": row["started_at"].isoformat() if hasattr(row["started_at"], "isoformat") else row["started_at"],
                "summary": summary or {
                    "net_result": net,
                    "roi_percent": net / initial * 100 if initial > 0 else None,
                    "max_drawdown": float(row["maximum_drawdown"] or 0),
                },
            })
        return sessions

    rows = db.query(SimulationSession).order_by(SimulationSession.id.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "strategy_name": row.strategy_name,
            "status": row.status,
            "rounds_simulated": row.rounds_simulated,
            "stop_reason": row.stop_reason,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "summary": json.loads(row.summary_json) if row.summary_json else {},
        }
        for row in rows
    ]


@router.get("/strategies/sessions/{session_id}")
def get_session(session_id: str, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    if user.get("auth_provider") == "supabase":
        user_id = user.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="A verified Supabase user is required to view a simulation.")
        try:
            client = SupabaseUserClient(user["access_token"])
            rows = client.select(
                "simulation_sessions",
                {"id": f"eq.{session_id}", "user_id": f"eq.{user_id}", "limit": "1"},
                columns="id,status,total_bets,started_at,initial_balance,net_result,maximum_drawdown,metadata,strategy_id",
            )
            if not rows:
                raise HTTPException(status_code=404, detail="Session not found")
            row = rows[0]
            bet_rows = client.select(
                "simulation_bets",
                {"session_id": f"eq.{session_id}", "order": "bet_index.asc"},
                columns="source_round_id,bet_index,simulated_stake,cashout_multiplier,actual_multiplier,cashed_out,payout,profit,bankroll_after",
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Simulation detail could not be loaded under the current account.") from exc
        metadata = _json_object(row.get("metadata"))
        summary = metadata.get("summary") if isinstance(metadata.get("summary"), dict) else {}
        return {
            "id": str(row["id"]),
            "strategy_name": (metadata.get("strategy") or {}).get("name", "Simulation"),
            "status": row.get("status"),
            "rounds_simulated": summary.get("rounds_simulated", row.get("total_bets")),
            "stop_reason": summary.get("stop_reason"),
            "source": metadata.get("source"),
            "source_note": metadata.get("source_note"),
            "config": metadata.get("strategy", {}),
            "summary": summary,
            "bets": [
                {
                    "round_id": bet.get("source_round_id") or f"{'Synthetic' if metadata.get('source') == 'generated' else 'Provided'} round {bet.get('bet_index')}",
                    "stake": float(bet.get("simulated_stake") or 0),
                    "cashout_target": float(bet.get("cashout_multiplier") or 0),
                    "actual_multiplier": float(bet.get("actual_multiplier") or bet.get("simulated_result") or 0),
                    "cashed_out": bool(bet.get("cashed_out")),
                    "payout": float(bet.get("payout") or 0),
                    "profit": float(bet.get("profit") or 0),
                    "bankroll_after": float(bet.get("bankroll_after") or 0),
                }
                for bet in bet_rows
            ],
        }
    if _is_supabase_schema(db):
        user_id = user.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="A verified Supabase user is required to view a simulation.")
        row = db.execute(
            text(
                """
                SELECT CAST(s.id AS TEXT) AS id, s.status, s.total_bets, s.started_at,
                       s.initial_balance, s.net_result, s.maximum_drawdown, s.metadata,
                       strategy.name AS persisted_strategy_name
                FROM simulation_sessions AS s
                LEFT JOIN strategies AS strategy ON strategy.id = s.strategy_id
                WHERE s.id = :session_id AND s.user_id = :user_id
                LIMIT 1
                """
            ),
            {"session_id": session_id, "user_id": user_id},
        ).mappings().first()
        if not row:
            raise HTTPException(status_code=404, detail="Session not found")
        metadata = _json_object(row["metadata"])
        bets = db.execute(
            text(
                """
                SELECT COALESCE(source_round_id, 'Generated round ' || bet_index::text) AS round_id,
                       simulated_stake AS stake, cashout_multiplier AS cashout_target,
                       actual_multiplier, cashed_out, payout, profit, bankroll_after
                FROM simulation_bets
                WHERE session_id = :session_id
                ORDER BY bet_index ASC, created_at ASC
                """
            ),
            {"session_id": session_id},
        ).mappings().all()
        return {
            "id": row["id"],
            "strategy_name": row["persisted_strategy_name"] or (metadata.get("strategy") or {}).get("name", "Simulation"),
            "status": row["status"],
            "rounds_simulated": (metadata.get("summary") or {}).get("rounds_simulated", row["total_bets"]),
            "stop_reason": (metadata.get("summary") or {}).get("stop_reason"),
            "source": metadata.get("source"),
            "source_note": metadata.get("source_note"),
            "config": metadata.get("strategy", {}),
            "summary": metadata.get("summary", {}),
            "bets": [dict(bet) for bet in bets],
        }

    try:
        legacy_id = int(session_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Session not found") from None
    row = db.query(SimulationSession).filter(SimulationSession.id == legacy_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    bets = db.query(SimulationBet).filter(SimulationBet.session_id == legacy_id).order_by(SimulationBet.id.asc()).all()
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
                "round_id": bet.round_id,
                "stake": bet.stake,
                "cashout_target": bet.cashout_target,
                "actual_multiplier": bet.actual_multiplier,
                "cashed_out": bet.cashed_out,
                "payout": bet.payout,
                "profit": bet.profit,
                "bankroll_after": bet.bankroll_after,
            }
            for bet in bets
        ],
    }
