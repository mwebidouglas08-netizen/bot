
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from ..models.models import Round, MonitoringEvent, AuditLog


class RoundProcessor:
    def __init__(self, db: Session):
        self.db = db

    def ingest_round(self, *, round_id: str, multiplier: Optional[float], status: str, source: str, timestamp: Optional[datetime] = None, raw_payload: Optional[dict[str, Any]] = None) -> tuple[Round, bool]:
        ts = timestamp or datetime.utcnow()
        existing = self.db.query(Round).filter(Round.round_id == str(round_id)).first()
        if existing:
            # Update only safe fields if missing
            changed = False
            if existing.multiplier is None and multiplier is not None:
                existing.multiplier = float(multiplier)
                changed = True
            if existing.status != status and status:
                existing.status = status
                changed = True
            if changed:
                self.db.add(AuditLog(actor="system", action="round_updated", target=str(round_id), detail_json=json.dumps({"source": source})))
            self._event("round_duplicate", round_id=str(round_id), source=source, payload={"status": status, "multiplier": multiplier}, dedupe_key=f"dup:{status}:{multiplier}")
            self.db.commit()
            self.db.refresh(existing)
            return existing, False

        row = Round(
            round_id=str(round_id),
            timestamp=ts,
            multiplier=float(multiplier) if multiplier is not None else None,
            status=status,
            source=source,
            raw_payload=json.dumps(raw_payload) if raw_payload is not None else None,
        )
        self.db.add(row)
        self._event("round_ingested", round_id=str(round_id), source=source, payload={"status": status, "multiplier": multiplier}, dedupe_key=f"ingest:{status}:{multiplier}")
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self.db.query(Round).filter(Round.round_id == str(round_id)).first()
            if existing is None:
                raise
            return existing, False
        self.db.refresh(row)
        return row, True

    def _event(self, event_type: str, *, round_id: Optional[str], source: str, payload: dict[str, Any], dedupe_key: str) -> None:
        evt = MonitoringEvent(
            event_type=event_type,
            round_id=str(round_id) if round_id is not None else None,
            payload_json=json.dumps(payload),
            source=source,
            dedupe_key=dedupe_key[:250],
        )
        self.db.add(evt)
        try:
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            # duplicate event is ignored
            # reopen transaction context by adding nothing; caller will commit
            pass
