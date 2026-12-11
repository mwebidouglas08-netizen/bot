from __future__ import annotations

import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import FairnessRecord, ServerSeedCommitment, AuditLog, Round
from ...schemas.common import FairnessVerifyRequest, FairnessVerifyResponse
from ...security.auth import get_current_user
from ...services.fairness_verifier import verify_fairness, sha256_hex

router = APIRouter()


def _cols(db: Session, table: str) -> set[str]:
    return {column["name"] for column in inspect(db.get_bind()).get_columns(table)}


def _resolve_round_uuid(db: Session, external_round_id: str) -> str | None:
    cols = _cols(db, "rounds")
    if "external_round_id" not in cols:
        return None
    row = db.execute(text("SELECT CAST(id AS TEXT) AS id FROM rounds WHERE external_round_id=:rid LIMIT 1"), {"rid": external_round_id}).mappings().first()
    return row["id"] if row else None


@router.post("/fairness/verify", response_model=FairnessVerifyResponse)
def verify(payload: FairnessVerifyRequest, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    result = verify_fairness(payload.model_dump())
    if result.round_id:
        round_cols = _cols(db, "rounds")
        fairness_cols = _cols(db, "fairness_records")
        if "external_round_id" in round_cols:
            # Supabase schema
            round_uuid = _resolve_round_uuid(db, result.round_id)
            if not round_uuid:
                row = db.execute(text(
                    """
                    INSERT INTO rounds (external_round_id, crash_multiplier, round_status, source_type, payload)
                    VALUES (:rid, :mult, 'completed', 'unknown', CAST(:payload AS jsonb))
                    ON CONFLICT (external_round_id) DO UPDATE SET external_round_id=EXCLUDED.external_round_id
                    RETURNING CAST(id AS TEXT) AS id
                    """
                ), {
                    "rid": result.round_id,
                    "mult": result.recorded_multiplier,
                    "payload": json.dumps({"verification_status": result.verification_status}),
                }).mappings().first()
                round_uuid = row["id"] if row else _resolve_round_uuid(db, result.round_id)
            existing = db.execute(text("SELECT CAST(id AS TEXT) AS id FROM fairness_records WHERE CAST(round_id AS TEXT)=:rid ORDER BY created_at DESC LIMIT 1"), {"rid": str(round_uuid)}).mappings().first() if round_uuid else None
            details = {"notes": result.verification_notes, "commitment_valid": result.server_seed_commitment_valid}
            if existing:
                db.execute(text(
                    """
                    UPDATE fairness_records
                    SET server_seed_hash=:server_seed_hash, hash_algorithm=:algorithm,
                        calculated_multiplier=:calculated_multiplier, recorded_multiplier=:recorded_multiplier,
                        verification_status=:verification_status, verification_details=CAST(:details AS jsonb)
                    WHERE CAST(id AS TEXT)=:id
                    """
                ), {
                    "id": existing["id"],
                    "server_seed_hash": result.server_seed_hash,
                    "algorithm": result.algorithm,
                    "calculated_multiplier": result.calculated_multiplier,
                    "recorded_multiplier": result.recorded_multiplier,
                    "verification_status": result.verification_status,
                    "details": json.dumps(details),
                })
            else:
                db.execute(text(
                    """
                    INSERT INTO fairness_records
                    (round_id, server_seed_hash, hash_algorithm, calculated_multiplier, recorded_multiplier, verification_status, verification_details)
                    VALUES (CAST(:round_id AS uuid), :server_seed_hash, :algorithm, :calculated_multiplier, :recorded_multiplier, :verification_status, CAST(:details AS jsonb))
                    """
                ), {
                    "round_id": round_uuid,
                    "server_seed_hash": result.server_seed_hash,
                    "algorithm": result.algorithm,
                    "calculated_multiplier": result.calculated_multiplier,
                    "recorded_multiplier": result.recorded_multiplier,
                    "verification_status": result.verification_status,
                    "details": json.dumps(details),
                })
            db.commit()
        else:
            existing_round = db.query(Round).filter(Round.round_id == result.round_id).first()
            if not existing_round:
                existing_round = Round(
                    round_id=result.round_id,
                    multiplier=result.recorded_multiplier,
                    status="completed",
                    source="fairness_verification",
                    raw_payload=json.dumps({"verification_status": result.verification_status}),
                )
                db.add(existing_round)
                db.flush()
            rec = db.query(FairnessRecord).filter(FairnessRecord.round_id == result.round_id).first()
            if not rec:
                rec = FairnessRecord(round_id=result.round_id)
                db.add(rec)
            rec.server_seed = None
            rec.server_seed_hash = result.server_seed_hash
            rec.client_seeds_json = json.dumps([])
            rec.nonce = None
            rec.combined_hash = None
            rec.hex_value = None
            rec.decimal_value = None
            rec.calculated_multiplier = result.calculated_multiplier
            rec.recorded_multiplier = result.recorded_multiplier
            rec.algorithm = result.algorithm
            rec.verification_status = result.verification_status
            rec.verification_notes = result.verification_notes
            db.commit()
    return FairnessVerifyResponse(**result.to_dict())


@router.get("/fairness/records", response_model=List[dict])
def list_records(limit: int = 100, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    limit = max(1, min(limit, 1000))
    columns = {column["name"] for column in inspect(db.get_bind()).get_columns("fairness_records")}
    if "client_seeds" in columns:
        rows = db.execute(
            text(
                """
                SELECT CAST(f.id AS TEXT) AS id,
                       r.external_round_id AS round_id,
                       f.server_seed_hash,
                       f.client_seeds,
                       f.extracted_hex AS hex_value,
                       CAST(f.extracted_decimal AS TEXT) AS decimal_value,
                       f.calculated_multiplier,
                       f.recorded_multiplier,
                       f.hash_algorithm AS algorithm,
                       f.verification_status,
                       f.verification_details AS verification_notes,
                       f.created_at
                FROM fairness_records AS f
                LEFT JOIN rounds AS r ON r.id = f.round_id
                ORDER BY f.created_at DESC, f.id DESC
                LIMIT :limit
                """
            ),
            {"limit": limit},
        ).mappings()
        records = []
        for row in rows:
            notes = row["verification_notes"]
            if isinstance(notes, str):
                try:
                    notes = json.dumps(json.loads(notes), sort_keys=True)
                except ValueError:
                    pass
            elif notes is not None:
                if isinstance(notes, dict) and "notes" in notes:
                    notes = notes.get("notes")
                else:
                    notes = json.dumps(notes, sort_keys=True)
            seeds = row["client_seeds"] or []
            if isinstance(seeds, str):
                try:
                    seeds = json.loads(seeds)
                except ValueError:
                    seeds = []
            records.append({
                **dict(row),
                "client_seeds": seeds,
                "verification_notes": notes,
                "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
            })
        return records

    rows = db.query(FairnessRecord).order_by(FairnessRecord.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "round_id": r.round_id,
            "server_seed_hash": r.server_seed_hash,
            "client_seeds": json.loads(r.client_seeds_json) if r.client_seeds_json else [],
            "hex_value": r.hex_value,
            "decimal_value": r.decimal_value,
            "calculated_multiplier": r.calculated_multiplier,
            "recorded_multiplier": r.recorded_multiplier,
            "algorithm": r.algorithm,
            "verification_status": r.verification_status,
            "verification_notes": r.verification_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/fairness/commitments/check")
def check_commitment(payload: dict, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    server_seed = (payload.get("server_seed") or "").strip()
    server_seed_hash = (payload.get("server_seed_hash") or "").strip().lower()
    if not server_seed or not server_seed_hash:
        raise HTTPException(status_code=400, detail="server_seed and server_seed_hash are required")
    computed = sha256_hex(server_seed)
    valid = computed == server_seed_hash
    cols = _cols(db, "server_seed_commitments")
    if "commitment_hash" in cols:
        db.execute(text(
            """
            INSERT INTO server_seed_commitments (commitment_hash, commitment_algorithm, commitment_status, revealed_at)
            VALUES (:hash, 'SHA-256', :status, now())
            """
        ), {"hash": server_seed_hash, "status": "verified" if valid else "failed"})
    else:
        rec = ServerSeedCommitment(
            server_seed_hash=server_seed_hash,
            server_seed=None,
            source=payload.get("source") or "manual",
            verified=valid,
            notes="Commitment matches SHA-256(server_seed)." if valid else "Commitment mismatch.",
        )
        db.add(rec)
    db.commit()
    return {"valid": valid, "computed_hash": computed, "provided_hash": server_seed_hash}


@router.get("/fairness/commitments")
def list_commitments(limit: int = 100, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    cols = _cols(db, "server_seed_commitments")
    limit = max(1, min(limit, 1000))
    if "commitment_hash" in cols:
        rows = db.execute(text(
            """
            SELECT CAST(id AS TEXT) AS id, commitment_hash AS server_seed_hash, (commitment_status='verified') AS verified,
                   'server_seed_commitment' AS source, commitment_status AS notes, created_at
            FROM server_seed_commitments ORDER BY created_at DESC, id DESC LIMIT :limit
            """
        ), {"limit": limit}).mappings().all()
        return [{**dict(r), "created_at": r["created_at"].isoformat() if hasattr(r["created_at"], "isoformat") else r["created_at"]} for r in rows]
    rows = db.query(ServerSeedCommitment).order_by(ServerSeedCommitment.id.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "server_seed_hash": r.server_seed_hash,
            "verified": r.verified,
            "source": r.source,
            "notes": r.notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
