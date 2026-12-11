
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import List, Optional, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import Round, AuditLog
from ...schemas.common import RoundCreate, RoundOut
from ...security.auth import require_admin
from ...services.round_processor import RoundProcessor
from ...services.round_schema import resolve_round_read_columns

router = APIRouter()


def _normalize_source(source: Optional[str]) -> str:
    s = (source or "historical_import").strip().lower()
    mapping = {
        "import": "historical_import",
        "imported": "historical_import",
        "live": "authorized_live",
        "authorized_api": "authorized_live",
    }
    return mapping.get(s, s)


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

    columns = resolve_round_read_columns(db)
    conditions = []
    params: dict[str, object] = {"limit": limit, "offset": offset}
    if source:
        conditions.append(f"{columns.source} = :source")
        params["source"] = _normalize_source(source)
    if search:
        conditions.append(f"LOWER(CAST({columns.round_id} AS TEXT)) LIKE :search ESCAPE '!'")
        escaped = search.lower().replace("!", "!!").replace("%", "!%").replace("_", "!_")
        params["search"] = f"%{escaped}%"
    if min_multiplier is not None:
        conditions.append(f"{columns.multiplier} >= :min_multiplier")
        params["min_multiplier"] = min_multiplier
    if max_multiplier is not None:
        conditions.append(f"{columns.multiplier} <= :max_multiplier")
        params["max_multiplier"] = max_multiplier
    if start_at is not None:
        conditions.append(f"{columns.timestamp} >= :start_at")
        params["start_at"] = start_at
    if end_at is not None:
        conditions.append(f"{columns.timestamp} <= :end_at")
        params["end_at"] = end_at
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    count_params = {key: value for key, value in params.items() if key not in {"limit", "offset"}}
    count = db.execute(text(f"SELECT count(*) FROM rounds {where}"), count_params).scalar_one()

    round_time = columns.timestamp
    ordering = {
        "newest": f"{round_time} DESC NULLS LAST, id DESC",
        "oldest": f"{round_time} ASC NULLS FIRST, id ASC",
        "multiplier_desc": f"{columns.multiplier} DESC NULLS LAST, {round_time} DESC NULLS LAST, id DESC",
        "multiplier_asc": f"{columns.multiplier} ASC NULLS FIRST, {round_time} DESC NULLS LAST, id DESC",
    }[sort]
    rows = db.execute(
        text(
            f"""
            SELECT CAST(id AS TEXT) AS id,
                   {columns.round_id} AS round_id,
                   {round_time} AS timestamp,
                   {columns.multiplier} AS multiplier,
                   {columns.status} AS status,
                   {columns.source} AS source
            FROM rounds {where}
            ORDER BY {ordering}
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()
    response.headers["X-Total-Count"] = str(count)
    response.headers["Access-Control-Expose-Headers"] = "X-Total-Count, X-Request-ID"
    return [dict(row) for row in rows]


@router.get("/rounds/{round_id}", response_model=RoundOut)
def get_round(round_id: str, db: Session = Depends(get_db)):
    columns = resolve_round_read_columns(db)
    row = db.execute(
        text(
            f"""
            SELECT CAST(id AS TEXT) AS id,
                   {columns.round_id} AS round_id,
                   {columns.timestamp} AS timestamp,
                   {columns.multiplier} AS multiplier,
                   {columns.status} AS status,
                   {columns.source} AS source
            FROM rounds
            WHERE {columns.round_id} = :round_id
            LIMIT 1
            """
        ),
        {"round_id": round_id},
    ).mappings().first()
    if not row:
        raise HTTPException(status_code=404, detail="Round not found")
    return dict(row)


@router.post("/rounds/import", response_model=dict)
def import_rounds(payload: List[RoundCreate], db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    if not payload:
        raise HTTPException(status_code=400, detail="Import payload must contain at least one round record")
    if len(payload) > 5000:
        raise HTTPException(status_code=413, detail="Import batch too large (max 5000 records)")

    processor = RoundProcessor(db)
    created = 0
    duplicates = 0
    rejected = 0
    errors: List[dict] = []
    seen_ids: set[str] = set()

    for idx, item in enumerate(payload):
        round_id = str(item.round_id).strip()
        if not round_id:
            rejected += 1
            errors.append({"index": idx, "round_id": item.round_id, "error": "round_id is required"})
            continue
        if round_id in seen_ids:
            duplicates += 1
            errors.append({"index": idx, "round_id": round_id, "error": "duplicate round_id in payload"})
            continue
        seen_ids.add(round_id)

        if item.multiplier is None and item.status in {"completed", "end"}:
            rejected += 1
            errors.append({"index": idx, "round_id": round_id, "error": "multiplier is required for completed/end rounds"})
            continue

        ts = item.timestamp
        if ts is not None:
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            # Future timestamps are rejected.
            if ts > datetime.now(timezone.utc):
                rejected += 1
                errors.append({"index": idx, "round_id": round_id, "error": "timestamp cannot be in the future"})
                continue
        source = _normalize_source(item.source)
        if source not in {"authorized_live", "historical_import", "simulation", "unknown"}:
            rejected += 1
            errors.append({"index": idx, "round_id": round_id, "error": f"unsupported source '{item.source}'"})
            continue

        try:
            _, was_created = processor.ingest_round(
                round_id=round_id,
                multiplier=item.multiplier,
                status=item.status,
                source=source,
                timestamp=ts,
                raw_payload=item.raw_payload,
            )
            if was_created:
                created += 1
            else:
                duplicates += 1
        except Exception as exc:
            rejected += 1
            errors.append({"index": idx, "round_id": round_id, "error": f"ingest_failed:{type(exc).__name__}"})

    db.add(AuditLog(
        actor=user.get("username", "admin"),
        action="rounds_imported",
        target="rounds",
        detail_json=json.dumps({
            "received": len(payload),
            "created": created,
            "duplicates": duplicates,
            "rejected": rejected,
        })
    ))
    db.commit()
    return {
        "received": len(payload),
        "imported": created,
        "created": created,
        "duplicates": duplicates,
        "rejected": rejected,
        "updated_or_duplicates": duplicates,
        "errors": errors[:100],
    }


@router.delete("/rounds/{round_id}")
def delete_round(round_id: str, db: Session = Depends(get_db), user: dict = Depends(require_admin)):
    row = db.query(Round).filter(Round.round_id == round_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Round not found")
    db.delete(row)
    db.add(AuditLog(actor=user["username"], action="round_deleted", target=round_id, detail_json=json.dumps({})))
    db.commit()
    return {"deleted": round_id}
