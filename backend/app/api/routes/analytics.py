
from __future__ import annotations

import json
from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import Round, SimulationSession, MonitoringEvent, FairnessRecord

router = APIRouter()


@router.get("/analytics/overview")
def overview(db: Session = Depends(get_db)):
    rounds = db.query(Round).order_by(Round.timestamp.desc()).limit(500).all()
    total = db.query(Round).count()
    latest = rounds[0] if rounds else None
    multipliers = [r.multiplier for r in rounds if r.multiplier is not None]
    avg = sum(multipliers) / len(multipliers) if multipliers else None
    max_m = max(multipliers) if multipliers else None
    min_m = min(multipliers) if multipliers else None
    under_2 = sum(1 for m in multipliers if m < 2.0)
    over_10 = sum(1 for m in multipliers if m >= 10.0)

    sessions = db.query(SimulationSession).order_by(SimulationSession.id.desc()).limit(20).all()
    sim_net = 0.0
    for s in sessions:
        try:
            summary = json.loads(s.summary_json) if s.summary_json else {}
            sim_net += float(summary.get("net_result", 0.0))
        except Exception:
            pass

    fairness_verified = db.query(FairnessRecord).filter(FairnessRecord.verification_status == "VERIFIED").count()
    fairness_total = db.query(FairnessRecord).count()
    recent_events = db.query(MonitoringEvent).order_by(MonitoringEvent.id.desc()).limit(10).all()

    return {
        "total_rounds": total,
        "latest_round": {
            "round_id": latest.round_id,
            "multiplier": latest.multiplier,
            "status": latest.status,
            "timestamp": latest.timestamp.isoformat() if latest and latest.timestamp else None,
            "source": latest.source,
        } if latest else None,
        "average_multiplier": round(avg, 4) if avg is not None else None,
        "max_multiplier": max_m,
        "min_multiplier": min_m,
        "under_2_rate": (under_2 / len(multipliers)) if multipliers else None,
        "over_10_rate": (over_10 / len(multipliers)) if multipliers else None,
        "recent_multipliers": [r.multiplier for r in rounds[:50] if r.multiplier is not None],
        "simulation_net_last_20": round(sim_net, 2),
        "fairness_verified": fairness_verified,
        "fairness_total": fairness_total,
        "recent_events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "round_id": e.round_id,
                "source": e.source,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in recent_events
        ],
    }


@router.get("/analytics/distribution")
def distribution(db: Session = Depends(get_db)):
    rows = db.query(Round).filter(Round.multiplier.isnot(None)).order_by(Round.timestamp.desc()).limit(2000).all()
    buckets = Counter()
    for r in rows:
        m = float(r.multiplier)
        if m < 1.5:
            b = "1.00-1.49"
        elif m < 2.0:
            b = "1.50-1.99"
        elif m < 3.0:
            b = "2.00-2.99"
        elif m < 5.0:
            b = "3.00-4.99"
        elif m < 10.0:
            b = "5.00-9.99"
        else:
            b = "10.00+"
        buckets[b] += 1
    order = ["1.00-1.49", "1.50-1.99", "2.00-2.99", "3.00-4.99", "5.00-9.99", "10.00+"]
    return {"total": len(rows), "buckets": [{"bucket": k, "count": buckets.get(k, 0)} for k in order]}
