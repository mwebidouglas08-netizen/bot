
from __future__ import annotations

import asyncio
import json
import random
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal
from ..models.models import MonitoringEvent, AuditLog
from .round_processor import RoundProcessor


class MonitorState:
    def __init__(self) -> None:
        self.running = False
        self.source = "simulated"
        self.last_heartbeat: Optional[datetime] = None
        self.last_round_id: Optional[str] = None
        self.last_error: Optional[str] = None
        self.connected = False
        self.total_ingested = 0


monitor_state = MonitorState()


def _log_event(db: Session, event_type: str, source: str, payload: dict, round_id: Optional[str] = None) -> None:
    db.add(MonitoringEvent(
        event_type=event_type,
        round_id=str(round_id) if round_id else None,
        payload_json=json.dumps(payload),
        source=source,
        dedupe_key=f"{event_type}:{round_id}:{payload.get('ts','')}"[:250],
    ))
    db.commit()


def _simulated_multiplier(rng: random.Random) -> float:
    u = max(1e-9, 1.0 - rng.random())
    m = min(1000.0, 0.99 / u)
    m = (int(m * 100) / 100.0) * 0.97
    m = int(m * 100) / 100.0
    return max(1.0, m)


async def monitor_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    monitor_state.running = True
    monitor_state.source = settings.monitor_source
    monitor_state.connected = True
    monitor_state.last_error = None
    rng = random.Random(42)
    seq = int(datetime.utcnow().timestamp())

    db = SessionLocal()
    try:
        db.add(AuditLog(actor="system", action="monitor_started", target=settings.monitor_source, detail_json=json.dumps({"source": settings.monitor_source})))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    while not stop_event.is_set():
        db = SessionLocal()
        try:
            source = settings.monitor_source
            monitor_state.source = source
            monitor_state.last_heartbeat = datetime.utcnow()

            if source == "simulated":
                seq += 1
                round_id = str(seq)
                mult = _simulated_multiplier(rng)
                processor = RoundProcessor(db)
                row, created = processor.ingest_round(
                    round_id=round_id,
                    multiplier=mult,
                    status="completed",
                    source="simulated",
                    timestamp=datetime.utcnow(),
                    raw_payload={"round_id": round_id, "multiplier": mult, "simulated": True},
                )
                monitor_state.last_round_id = row.round_id
                if created:
                    monitor_state.total_ingested += 1
                monitor_state.connected = True
                monitor_state.last_error = None
            elif source == "import":
                # Passive mode: data arrives via API/import endpoints.
                monitor_state.connected = True
                monitor_state.last_error = None
                _log_event(db, "monitor_idle", "import", {"message": "Import mode active; waiting for imported rounds.", "ts": datetime.utcnow().isoformat()})
            elif source == "authorized_api":
                # No undocumented SmartFox automation. Only a documented authorized operator API may be used.
                if not settings.authorized_operator_api_base_url:
                    monitor_state.connected = False
                    monitor_state.last_error = "AUTHORIZED_OPERATOR_API_BASE_URL not configured; authorized_api monitor cannot connect."
                    _log_event(db, "monitor_blocked", "authorized_api", {"reason": monitor_state.last_error, "ts": datetime.utcnow().isoformat()})
                else:
                    # Placeholder for a documented operator integration. We do not guess endpoints.
                    monitor_state.connected = False
                    monitor_state.last_error = "Authorized operator API adapter is not implemented because no documented operator API spec was provided in the local folder."
                    _log_event(db, "monitor_blocked", "authorized_api", {"reason": monitor_state.last_error, "ts": datetime.utcnow().isoformat()})
            else:
                monitor_state.connected = False
                monitor_state.last_error = f"Unknown monitor source: {source}"
                _log_event(db, "monitor_error", source, {"reason": monitor_state.last_error, "ts": datetime.utcnow().isoformat()})
        except Exception as e:
            db.rollback()
            monitor_state.connected = False
            monitor_state.last_error = str(e)
            try:
                db.add(MonitoringEvent(event_type="monitor_exception", round_id=None, payload_json=json.dumps({"error": str(e)}), source="system", dedupe_key=f"exc:{datetime.utcnow().isoformat()}"))
                db.commit()
            except Exception:
                db.rollback()
        finally:
            db.close()

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=max(0.5, float(settings.monitor_poll_seconds)))
        except asyncio.TimeoutError:
            pass

    monitor_state.running = False
    monitor_state.connected = False
    db = SessionLocal()
    try:
        db.add(AuditLog(actor="system", action="monitor_stopped", target=settings.monitor_source, detail_json=json.dumps({})))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
