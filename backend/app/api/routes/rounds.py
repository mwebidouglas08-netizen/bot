from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, List, Optional, Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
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
        "historical": "historical_import",
        "live": "authorized_live",
        "authorized_api": "authorized_live",
        "authorized": "authorized_live",
    }
    return mapping.get(s, s)


def _parse_timestamp(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        ts = value
    elif isinstance(value, (int, float)):
        # Support unix seconds or milliseconds.
        n = float(value)
        if n > 10_000_000_000:
            n = n / 1000.0
        ts = datetime.fromtimestamp(n, tz=timezone.utc)
    else:
        raw = str(value).strip()
        if not raw:
            return None
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        ts = datetime.fromisoformat(raw)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _coerce_round(value: dict[str, Any], index: int) -> RoundCreate:
    aliases = {
        "round_id": ["round_id", "id", "round", "roundId", "game_id", "gameId"],
        "multiplier": ["multiplier", "crash_multiplier", "crashMultiplier", "value", "x", "payout", "result"],
        "timestamp": ["timestamp", "time", "created_at", "createdAt", "date", "played_at", "source_timestamp"],
        "status": ["status", "round_status", "state"],
        "source": ["source", "source_type", "provider"],
    }
    normalized: dict[str, Any] = {}
    for field, keys in aliases.items():
        for key in keys:
            if key in value and value[key] not in (None, ""):
                normalized[field] = value[key]
                break
    if "round_id" not in normalized:
        raise ValueError(f"row {index}: round_id is required")
    if "multiplier" in normalized and isinstance(normalized["multiplier"], str):
        m = normalized["multiplier"].strip().lower().replace("x", "")
        normalized["multiplier"] = m
    if "timestamp" in normalized:
        normalized["timestamp"] = _parse_timestamp(normalized["timestamp"])
    if "status" not in normalized:
        normalized["status"] = "completed"
    if "source" not in normalized:
        normalized["source"] = "historical_import"
    return RoundCreate(**normalized)


def _parse_csv_bytes(content: bytes) -> list[dict[str, Any]]:
    text_content = content.decode("utf-8-sig")
    sample = text_content[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text_content), dialect=dialect)
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV file has no header row")
    return [dict(row) for row in reader]


def _parse_json_bytes(content: bytes) -> list[dict[str, Any]]:
    try:
        payload = json.loads(content.decode("utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc.msg}") from exc
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        for key in ("rounds", "items", "data", "records"):
            if isinstance(payload.get(key), list):
                rows = payload[key]
                break
        else:
            raise HTTPException(status_code=400, detail="JSON object must contain a rounds/items/data/records array")
    else:
        raise HTTPException(status_code=400, detail="JSON payload must be an array or object containing a rounds array")
    if not all(isinstance(row, dict) for row in rows):
        raise HTTPException(status_code=400, detail="Each round record must be a JSON object")
    return rows


def _import_rows(rows: list[dict[str, Any]], *, source_hint: Optional[str], db: Session, actor: str, filename: Optional[str]) -> dict[str, Any]:
    if not rows:
        raise HTTPException(status_code=400, detail="Import payload must contain at least one round record")
    if len(rows) > 10000:
        raise HTTPException(status_code=413, detail="Import batch too large (max 10000 records)")

    processor = RoundProcessor(db)
    created = 0
    duplicates = 0
    rejected = 0
    errors: List[dict[str, Any]] = []
    seen_ids: set[str] = set()
    batch_size = 500
    total = len(rows)

    for idx, raw in enumerate(rows):
        try:
            item = _coerce_round(raw, idx)
        except Exception as exc:
            rejected += 1
            errors.append({"index": idx, "round_id": raw.get("round_id") if isinstance(raw, dict) else None, "error": str(exc)})
            continue

        round_id = str(item.round_id).strip()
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
            if ts > datetime.now(timezone.utc):
                rejected += 1
                errors.append({"index": idx, "round_id": round_id, "error": "timestamp cannot be in the future"})
                continue

        source = _normalize_source(source_hint or item.source)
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

        if (idx + 1) % batch_size == 0:
            db.commit()

    db.add(AuditLog(
        actor=actor,
        action="rounds_imported",
        target=filename or "rounds",
        detail_json=json.dumps({
            "filename": filename,
            "received": total,
            "created": created,
            "duplicates": duplicates,
            "rejected": rejected,
            "source_hint": source_hint,
        })
    ))
    db.commit()
    return {
        "status": "completed",
        "filename": filename,
        "received": total,
        "processed": total,
        "imported": created,
        "created": created,
        "duplicates": duplicates,
        "rejected": rejected,
        "updated_or_duplicates": duplicates,
        "errors": errors[:100],
        "error_count": len(errors),
        "progress": {"processed": total, "total": total, "percent": 100},
    }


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
    rows = [item.model_dump(mode="json") for item in payload]
    return _import_rows(rows, source_hint=None, db=db, actor=user.get("username", "admin"), filename=None)


@router.post("/rounds/import/file", response_model=dict)
async def import_rounds_file(
    file: UploadFile = File(...),
    source: Optional[str] = Query(default="historical_import", max_length=64),
    db: Session = Depends(get_db),
    user: dict = Depends(require_admin),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded file is too large (max 10MB)")
    name = (file.filename or "upload").lower()
    if name.endswith(".csv") or file.content_type in {"text/csv", "application/vnd.ms-excel"}:
        rows = _parse_csv_bytes(content)
    elif name.endswith(".json") or file.content_type in {"application/json", "text/json"}:
        rows = _parse_json_bytes(content)
    else:
        # Try JSON then CSV for generic content types.
        try:
            rows = _parse_json_bytes(content)
        except HTTPException:
            rows = _parse_csv_bytes(content)
    return _import_rows(rows, source_hint=source, db=db, actor=user.get("username", "admin"), filename=file.filename)


@router.get("/rounds/import/schema", response_model=dict)
def import_schema():
    return {
        "formats": ["json", "csv"],
        "max_records": 10000,
        "max_file_size_bytes": 10 * 1024 * 1024,
        "required_fields": ["round_id"],
        "supported_fields": {
            "round_id": "string (required, unique)",
            "multiplier": "number >= 1.0 (required for completed/end rounds)",
            "timestamp": "ISO-8601 datetime or unix seconds/milliseconds (optional)",
            "status": "bet|run|end|completed|unknown (optional, default completed)",
            "source": "historical_import|authorized_live|simulation|unknown (optional, default historical_import)",
            "raw_payload": "object (optional, JSON body import only)",
        },
        "csv_headers": {
            "accepted_aliases": {
                "round_id": ["round_id", "id", "round", "game_id"],
                "multiplier": ["multiplier", "crash_multiplier", "x", "payout", "result"],
                "timestamp": ["timestamp", "time", "created_at", "date"],
                "status": ["status", "round_status"],
                "source": ["source", "source_type"],
            }
        },
        "json_shapes": [
            [{"round_id": "123", "multiplier": 2.34, "timestamp": "2026-01-01T00:00:00Z"}],
            {"rounds": [{"round_id": "123", "multiplier": 2.34}]},
        ],
        "dedupe": "Duplicate round_id values are skipped (payload duplicates and existing DB rows).",
        "batch_processing": "Rows are validated per record and committed in chunks of 500.",
        "auth": "Admin Supabase-authenticated session required.",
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
