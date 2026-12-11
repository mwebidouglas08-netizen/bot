
from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import Round, AuditLog
from ...schemas.common import RoundCreate, RoundOut
from ...security.auth import get_authenticated_user_context, require_admin
from ...services.supabase_client import SupabaseUserClient
from ...services.round_processor import RoundProcessor
from ...services.round_schema import resolve_round_read_columns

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

    columns = resolve_round_read_columns(db)
    conditions = []
    params: dict[str, object] = {"limit": limit, "offset": offset}
    if source:
        conditions.append(f"{columns.source} = :source")
        params["source"] = source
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
def import_rounds(
    payload: List[RoundCreate],
    db: Session = Depends(get_db),
    user: dict = Depends(get_authenticated_user_context),
):
    round_columns = {column["name"] for column in inspect(db.get_bind()).get_columns("rounds")}
    if "external_round_id" in round_columns:
        if user.get("auth_provider") != "supabase" or user.get("role") not in {"operator", "admin"}:
            raise HTTPException(status_code=403, detail="An authorized operator account is required for historical imports.")
        if not payload or len(payload) > 5000:
            raise HTTPException(status_code=400, detail="Provide 1 to 5000 historical rounds per import.")
        try:
            result = SupabaseUserClient(user["access_token"]).rpc(
                "import_historical_rounds",
                {
                    "p_rounds": [
                        {
                            "external_round_id": row.round_id.strip(),
                            "crash_multiplier": row.multiplier,
                            "round_status": row.status,
                            "source_timestamp": row.timestamp.isoformat() if row.timestamp else None,
                            "payload": row.raw_payload or {},
                        }
                        for row in payload
                    ]
                },
            )
        except Exception as exc:
            raise HTTPException(status_code=422, detail="Historical import was rejected. Check the CSV values and operator authorization.") from exc
        if not isinstance(result, dict):
            raise HTTPException(status_code=502, detail="Supabase returned an invalid historical import result.")
        return result

    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin role required in local legacy mode")
    processor = RoundProcessor(db)
    created = 0
    updated = 0
    for item in payload:
        _, was_created = processor.ingest_round(
            round_id=item.round_id,
            multiplier=item.multiplier,
            status=item.status,
            source="historical_import",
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
