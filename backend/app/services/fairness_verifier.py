from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class FairnessResult:
    round_id: Optional[str]
    server_seed_hash: Optional[str]
    server_seed_commitment_valid: Optional[bool]
    combined_hash: Optional[str]
    hex_value: Optional[str]
    decimal_value: Optional[str]
    calculated_multiplier: Optional[float]
    recorded_multiplier: Optional[float]
    matches_recorded: Optional[bool]
    algorithm: str
    verification_status: str
    verification_notes: str

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def verify_fairness(payload: dict[str, Any]) -> FairnessResult:
    """Verify only a SHA-256 seed commitment; never infer the crash formula.

    The repository does not contain an authoritative, independently validated
    specification for Aviator's preimage, nonce rules, extraction window or payout
    formula. Caller-provided hex/decimal values therefore cannot be treated as proof.
    """
    seed = payload.get("server_seed")
    commitment = payload.get("server_seed_hash")
    commitment = commitment.strip().lower() if isinstance(commitment, str) and commitment.strip() else None
    round_id = payload.get("round_id")
    algorithm = "sha256_commitment" if seed and commitment else str(payload.get("algorithm") or "unknown")

    commitment_valid: Optional[bool] = None
    status = "INSUFFICIENT_DATA"
    note = (
        "Commitment equality does not prove the crash outcome. The official preimage, "
        "hash reconstruction, extraction rules and multiplier formula are not independently established."
    )
    if seed and commitment:
        commitment_valid = sha256_hex(str(seed)) == commitment
        if not commitment_valid:
            status = "FAILED"
            note = "SHA-256(server_seed) does not match the supplied commitment. No crash outcome was evaluated."
        else:
            note = (
                "SHA-256(server_seed) matches the supplied commitment. This verifies commitment equality only; "
                "crash-outcome verification is INSUFFICIENT_DATA without an authoritative algorithm and independent vectors."
            )

    return FairnessResult(
        round_id=str(round_id) if round_id is not None else None,
        server_seed_hash=commitment,
        server_seed_commitment_valid=commitment_valid,
        combined_hash=None,
        hex_value=None,
        decimal_value=None,
        calculated_multiplier=None,
        recorded_multiplier=payload.get("recorded_multiplier"),
        matches_recorded=None,
        algorithm=algorithm,
        verification_status=status,
        verification_notes=note,
    )
