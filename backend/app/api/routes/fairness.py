from __future__ import annotations

import json
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import AuditLog, FairnessRecord, Round, ServerSeedCommitment
from ...schemas.common import FairnessVerifyRequest, FairnessVerifyResponse
from ...security.auth import get_authenticated_user_context
from ...services.fairness_verifier import sha256_hex, verify_fairness
from ...services.supabase_client import SupabaseUserClient

router = APIRouter()


def _columns(db: Session, table: str) -> set[str]:
    return {column["name"] for column in inspect(db.get_bind()).get_columns(table)}


def _supabase_fairness_schema(db: Session) -> bool:
    return {"owner_id", "verification_details", "hash_algorithm"}.issubset(_columns(db, "fairness_records"))


def _json_object(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, dict) else {}
        except ValueError:
            return {}
    return {}


def _json_array(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except ValueError:
            return []
    return []


def _persist_supabase_check(db: Session, result: Any, user: dict) -> None:
    access_token = user.get("access_token")
    if not user.get("user_id") or not access_token:
        raise HTTPException(status_code=401, detail="A verified Supabase account is required to persist a fairness check.")
    round_uuid = None
    if result.round_id:
        round_uuid = db.execute(
            text(
                """
                SELECT CAST(id AS TEXT) FROM rounds
                WHERE external_round_id = :round_id OR CAST(id AS TEXT) = :round_id
                LIMIT 1
                """
            ),
            {"round_id": result.round_id},
        ).scalar()
    details = {
        "verification_notes": result.verification_notes,
        "server_seed_commitment_valid": result.server_seed_commitment_valid,
        "matches_recorded": result.matches_recorded,
        "evidence_scope": "commitment equality only; no crash-outcome proof",
    }
    try:
        SupabaseUserClient(access_token).rpc(
            "record_fairness_check",
            {
                "p_record": {
                    "round_id": str(round_uuid) if round_uuid else None,
                    "server_seed_hash": result.server_seed_hash,
                    "hash_algorithm": result.algorithm,
                    "recorded_multiplier": result.recorded_multiplier,
                    "verification_status": result.verification_status,
                    "verification_details": details,
                }
            },
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="The fairness check could not be persisted.") from exc


@router.post("/fairness/verify", response_model=FairnessVerifyResponse)
def verify(
    payload: FairnessVerifyRequest,
    db: Session = Depends(get_db),
    user: dict = Depends(get_authenticated_user_context),
):
    result = verify_fairness(payload.model_dump())
    if _supabase_fairness_schema(db):
        _persist_supabase_check(db, result, user)
    elif result.round_id:
        # Isolated local legacy-schema support. Never create or alter a Supabase round
        # from caller-supplied multiplier evidence.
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
        record = FairnessRecord(round_id=result.round_id)
        record.server_seed = None
        record.server_seed_hash = result.server_seed_hash
        record.client_seeds_json = json.dumps([])
        record.nonce = None
        record.combined_hash = None
        record.hex_value = None
        record.decimal_value = None
        record.calculated_multiplier = result.calculated_multiplier
        record.recorded_multiplier = result.recorded_multiplier
        record.algorithm = result.algorithm
        record.verification_status = result.verification_status
        record.verification_notes = result.verification_notes
        db.add(record)
        db.commit()
    return FairnessVerifyResponse(**result.to_dict())


@router.get("/fairness/records", response_model=List[dict])
def list_records(
    limit: int = 100,
    db: Session = Depends(get_db),
    user: dict = Depends(get_authenticated_user_context),
):
    limit = max(1, min(limit, 1000))
    if user.get("auth_provider") == "supabase":
        if not user.get("user_id"):
            raise HTTPException(status_code=401, detail="A verified Supabase account is required to list fairness checks.")
        try:
            rows = SupabaseUserClient(user["access_token"]).select(
                "fairness_records",
                {"order": "created_at.desc", "limit": str(limit)},
                columns="id,owner_id,round_id,server_seed_hash,client_seeds,extracted_hex,extracted_decimal,calculated_multiplier,recorded_multiplier,hash_algorithm,verification_status,verification_details,created_at",
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Fairness history could not be loaded under the current account.") from exc
        records = []
        for row in rows:
            details = _json_object(row.get("verification_details"))
            records.append({
                "id": str(row["id"]),
                "round_id": row.get("round_id"),
                "server_seed_hash": row.get("server_seed_hash"),
                "client_seeds": _json_array(row.get("client_seeds")),
                "hex_value": row.get("extracted_hex"),
                "decimal_value": str(row["extracted_decimal"]) if row.get("extracted_decimal") is not None else None,
                "calculated_multiplier": row.get("calculated_multiplier"),
                "recorded_multiplier": row.get("recorded_multiplier"),
                "algorithm": row.get("hash_algorithm"),
                "verification_status": row.get("verification_status"),
                "verification_notes": json.dumps(details, sort_keys=True) if details else None,
                "created_at": row.get("created_at"),
            })
        return records

    if _supabase_fairness_schema(db):
        owner_id = user.get("user_id")
        if not owner_id:
            raise HTTPException(status_code=401, detail="A verified Supabase account is required to list fairness checks.")
        rows = db.execute(
            text(
                """
                SELECT CAST(f.id AS TEXT) AS id, CAST(f.round_id AS TEXT) AS round_id,
                       f.server_seed_hash, f.client_seeds, f.extracted_hex AS hex_value,
                       CAST(f.extracted_decimal AS TEXT) AS decimal_value,
                       f.calculated_multiplier, f.recorded_multiplier,
                       f.hash_algorithm AS algorithm, f.verification_status,
                       f.verification_details, f.created_at
                FROM fairness_records AS f
                WHERE f.owner_id = :owner_id
                ORDER BY f.created_at DESC, f.id DESC
                LIMIT :limit
                """
            ),
            {"owner_id": owner_id, "limit": limit},
        ).mappings()
        return [
            {
                **dict(row),
                "client_seeds": _json_array(row["client_seeds"]),
                "algorithm": row["algorithm"],
                "verification_notes": json.dumps(_json_object(row["verification_details"]), sort_keys=True),
                "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
            }
            for row in rows
        ]

    rows = db.query(FairnessRecord).order_by(FairnessRecord.id.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "round_id": row.round_id,
            "server_seed_hash": row.server_seed_hash,
            "client_seeds": json.loads(row.client_seeds_json) if row.client_seeds_json else [],
            "hex_value": row.hex_value,
            "decimal_value": row.decimal_value,
            "calculated_multiplier": row.calculated_multiplier,
            "recorded_multiplier": row.recorded_multiplier,
            "algorithm": row.algorithm,
            "verification_status": row.verification_status,
            "verification_notes": row.verification_notes,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]


@router.post("/fairness/commitments/check")
def check_commitment(
    payload: dict,
    db: Session = Depends(get_db),
    user: dict = Depends(get_authenticated_user_context),
):
    server_seed = (payload.get("server_seed") or "").strip()
    server_seed_hash = (payload.get("server_seed_hash") or "").strip().lower()
    if not server_seed or not server_seed_hash:
        raise HTTPException(status_code=400, detail="server_seed and server_seed_hash are required")
    result = verify_fairness({
        "server_seed": server_seed,
        "server_seed_hash": server_seed_hash,
        "algorithm": "sha256_commitment",
    })
    if _supabase_fairness_schema(db):
        _persist_supabase_check(db, result, user)
    else:
        record = ServerSeedCommitment(
            server_seed_hash=server_seed_hash,
            server_seed=None,
            source="manual_commitment_check",
            verified=result.server_seed_commitment_valid is True,
            notes=result.verification_notes,
        )
        db.add(record)
        db.commit()
    return {
        "valid": result.server_seed_commitment_valid is True,
        "computed_hash": sha256_hex(server_seed),
        "provided_hash": server_seed_hash,
        "verification_status": result.verification_status,
        "outcome_verification": "INSUFFICIENT_DATA",
        "notes": result.verification_notes,
    }


@router.get("/fairness/commitments")
def list_commitments(
    limit: int = 100,
    db: Session = Depends(get_db),
    user: dict = Depends(get_authenticated_user_context),
):
    limit = max(1, min(limit, 1000))
    if user.get("auth_provider") == "supabase":
        try:
            rows = SupabaseUserClient(user["access_token"]).select(
                "server_seed_commitments",
                {"order": "created_at.desc", "limit": str(limit)},
                columns="id,commitment_hash,commitment_algorithm,commitment_status,associated_round_id,published_at,revealed_at,created_at",
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Seed commitments could not be loaded under the current account.") from exc
        return [
            {
                "id": str(row["id"]),
                "server_seed_hash": row["commitment_hash"],
                "algorithm": row["commitment_algorithm"],
                "status": row["commitment_status"],
                "round_id": row["associated_round_id"],
                "verified": row["commitment_status"] == "verified",
                "created_at": row.get("created_at"),
            }
            for row in rows
        ]
    if "commitment_hash" in _columns(db, "server_seed_commitments"):
        rows = db.execute(
            text(
                """
                SELECT CAST(id AS TEXT) AS id, commitment_hash AS server_seed_hash,
                       commitment_algorithm AS algorithm, commitment_status AS status,
                       associated_round_id AS round_id, published_at, revealed_at, created_at
                FROM server_seed_commitments
                ORDER BY created_at DESC, id DESC
                LIMIT :limit
                """
            ),
            {"limit": limit},
        ).mappings()
        return [
            {
                **dict(row),
                "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else row["created_at"],
                "verified": row["status"] == "verified",
            }
            for row in rows
        ]

    rows = db.query(ServerSeedCommitment).order_by(ServerSeedCommitment.id.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "server_seed_hash": row.server_seed_hash,
            "verified": row.verified,
            "source": row.source,
            "notes": row.notes,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
        for row in rows
    ]
