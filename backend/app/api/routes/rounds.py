
from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import Round, AuditLog
from ...schemas.common import RoundCreate, RoundOut
from ...security.auth import require_admin
from ...services.round_processor import RoundProcessor

router = APIRouter()


@router.get("/rounds", response_model=List[RoundOut])
def list_rounds(
    response: Response,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    source: Optional[str] = Query(default=None, max_length=64),
    search: Optional[str] = Query(default=None, max_length=128),
    min_multiplier: Optional[float] = Query(default=None, ge=1),
    max_multiplier: Optional[float] = Query(default=None, ge=1),
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
    sort: Literal["newest", "oldest", "multiplier_desc", "multiplier_asc"] = "newest",
    db: Session = Depends(get_db),
):
    if min_multiplier is not None and max_multiplier is not None and min_multiplier > max_multiplier:
        raise HTTPException(status_code=422, detail="min_multiplier cannot exceed max_multiplier")
    if start_at is not None and end_at is not None and start_at > end_at:
        raise HTTPException(status_code=422, detail="start_at cannot be later than end_at")
    q = db.query(Round)
    if source:
        q = q.filter(Round.source == source)
    if search:
        q = q.filter(Round.round_id.contains(search, autoescape=True))
    if min_multiplier is not None:
        q = q.filter(Round.multiplier >= min_multiplier)
    if max_multiplier is not None:
        q = q.filter(Round.multiplier <= max_multiplier)
    if start_at is not None:
        q = q.filter(Round.timestamp >= start_at)
    if end_at is not None:
        q = q.filter(Round.timestamp <= end_at)
    total = q.count()
    if sort == "oldest":
        ordering = (Round.timestamp.asc(), Round.id.asc())
    elif sort == "multiplier_desc":
        ordering = (Round.multiplier.desc().nullslast(), Round.timestamp.desc(), Round.id.desc())
    elif sort == "multiplier_asc":
        ordering = (Round.multiplier.asc().nullsfirst(), Round.timestamp.desc(), Round.id.desc())
    else:
        ordering = (Round.timestamp.desc(), Round.id.desc())
    rows = q.order_by(*ordering).offset(offset).limit(limit).all()
    response.headers["X-Total-Count"] = str(total)
    response.headers["Access-Control-Expose-Headers"] = "X-Total-Count, X-Request-ID"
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
