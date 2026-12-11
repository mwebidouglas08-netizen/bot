from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal
from ..models.models import MonitoringEvent, AuditLog
from .round_processor import RoundProcessor


class MonitorState:
    def __init__(self) -> None:
        self.running = False
        self.source = "import"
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


def _authorized_source_configured(settings) -> bool:
    return bool(settings.authorized_operator_api_base_url and settings.authorized_operator_api_key)


async def monitor_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    monitor_state.running = True
    monitor_state.source = settings.monitor_source
    monitor_state.connected = False
    monitor_state.last_error = None

    db = SessionLocal()
    try:
        db.add(AuditLog(actor="system", action="monitor_started", target=settings.monitor_source, detail_json=json.dumps({"source": settings.monitor_source, "mode": "persistent_worker"})))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()

    consecutive_errors = 0
    while not stop_event.is_set():
        db = SessionLocal()
        try:
            source = settings.monitor_source
            monitor_state.source = source
            monitor_state.last_heartbeat = datetime.now(timezone.utc)

            if source == "import":
                monitor_state.connected = True
                monitor_state.last_error = None
                _log_event(db, "monitor_heartbeat", "import", {"message": "Import mode active; waiting for genuine imported rounds.", "ts": monitor_state.last_heartbeat.isoformat(), "worker": True})
                consecutive_errors = 0
            elif source == "authorized_api":
                # No undocumented SmartFox automation. Only a documented authorized operator API may be used.
                if not _authorized_source_configured(settings):
                    monitor_state.connected = False
                    monitor_state.last_error = "AUTHORIZED_OPERATOR_API_BASE_URL/API_KEY not configured; authorized_api monitor cannot connect."
                    _log_event(db, "monitor_blocked", "authorized_api", {"reason": monitor_state.last_error, "ts": monitor_state.last_heartbeat.isoformat()})
                else:
                    monitor_state.connected = False
                    monitor_state.last_error = "Authorized operator API adapter is not implemented because no documented operator API spec was provided. Live monitoring remains unavailable."
                    _log_event(db, "monitor_blocked", "authorized_api", {"reason": monitor_state.last_error, "ts": monitor_state.last_heartbeat.isoformat()})
                consecutive_errors = 0
            elif source == "simulated":
                monitor_state.connected = False
                monitor_state.last_error = "Simulated monitor source is disabled for production use. Use import or an authorized documented source."
                _log_event(db, "monitor_blocked", "simulation", {"reason": monitor_state.last_error, "ts": monitor_state.last_heartbeat.isoformat()})
                consecutive_errors = 0
            else:
                monitor_state.connected = False
                monitor_state.last_error = f"Unknown monitor source: {source}"
                _log_event(db, "monitor_error", source, {"reason": monitor_state.last_error, "ts": monitor_state.last_heartbeat.isoformat()})
                consecutive_errors += 1
        except Exception as e:
            db.rollback()
            monitor_state.connected = False
            monitor_state.last_error = str(e)
            consecutive_errors += 1
            try:
                db.add(MonitoringEvent(event_type="monitor_exception", round_id=None, payload_json=json.dumps({"error": str(e), "consecutive_errors": consecutive_errors}), source="system", dedupe_key=f"exc:{datetime.now(timezone.utc).isoformat()}:{consecutive_errors}"))
                db.commit()
            except Exception:
                db.rollback()
        finally:
            db.close()

        # Reconnect/backoff without claiming a live source.
        delay = max(0.5, float(settings.monitor_poll_seconds))
        if consecutive_errors:
            delay = min(60.0, delay * (2 ** min(consecutive_errors, 5)))
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass

    monitor_state.running = False
    monitor_state.connected = False
    db = SessionLocal()
    try:
        db.add(AuditLog(actor="system", action="monitor_stopped", target=settings.monitor_source, detail_json=json.dumps({"stopped_at": datetime.now(timezone.utc).isoformat()})))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
