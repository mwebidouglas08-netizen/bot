
from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import Round, AuditLog
from ...schemas.common import RoundCreate, RoundOut
from ...security.auth import require_admin
from ...services.round_processor import RoundProcessor

router = APIRouter()


@router.get("/rounds", response_model=List[RoundOut])
def list_rounds(
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    source: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Round)
    if source:
        q = q.filter(Round.source == source)
    rows = q.order_by(Round.timestamp.desc(), Round.id.desc()).offset(offset).limit(limit).all()
    return rows


@router.get("/rounds/{round_id}", response_model=RoundOut)
def get_round(round_id: str, db: Session = Depends(get_db)):
    row = db.query(Round).filter(Round.round_id == round_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Round not found")
    return row


@router.post("/rounds/import", response_model=dict)
def import_rounds(payload: List[RoundCreate], db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    processor = RoundProcessor(db)
    created = 0
    updated = 0
    for item in payload:
        _, was_created = processor.ingest_round(
            round_id=item.round_id,
            multiplier=item.multiplier,
            status=item.status,
            source=item.source or "imported",
            timestamp=item.timestamp,
            raw_payload=item.raw_payload,
        )
        if was_created:
            created += 1
        else:
            updated += 1
    db.add(AuditLog(actor=user["username"], action="rounds_imported", target="rounds", detail_json=json.dumps({"count": len(payload), "created": created, "updated": updated})))
    db.commit()
    return {"imported": len(payload), "created": created, "updated_or_duplicates": updated}


@router.delete("/rounds/{round_id}")
def delete_round(round_id: str, db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    row = db.query(Round).filter(Round.round_id == round_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Round not found")
    db.delete(row)
    db.add(AuditLog(actor=user["username"], action="round_deleted", target=round_id, detail_json=json.dumps({})))
    db.commit()
    return {"deleted": round_id}
