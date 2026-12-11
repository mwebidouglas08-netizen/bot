
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any, Optional


SUPPORTED_ALGORITHMS = {
    "spribe_sha512_52bit_3pct",
    "spribe_sha512_52bit_no_edge",
    "sha256_first8_hex_dec_mod",
}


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


def sha512_hex(value: str) -> str:
    return hashlib.sha512(value.encode("utf-8")).hexdigest()


def normalize_seed(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    v = value.strip()
    return v if v != "" else None


def normalize_client_seeds(client_seeds: Optional[list[str]]) -> list[str]:
    if not client_seeds:
        return []
    out = []
    for s in client_seeds:
        if s is None:
            continue
        sv = str(s).strip()
        if sv:
            out.append(sv)
    return out


def build_combined_seed_message(server_seed: str, client_seeds: list[str], nonce: Optional[int] = None) -> tuple[Optional[str], str]:
    """Build a preimage only when we have an explicitly supported/assumable pattern.

    Because the inspected bundle does not prove Aviator's exact concatenation, this
    function only returns a message for the explicit legacy/simple mode when there is
    exactly one client seed. Otherwise returns (None, reason).
    """
    if len(client_seeds) == 1:
        base = f"{server_seed}:{client_seeds[0]}"
        if nonce is not None:
            base = f"{base}:{nonce}"
        return base, "Used explicit simple preimage format server_seed:client_seed[:nonce] (only for explicitly selected simple mode)."
    return None, "INSUFFICIENT_DATA: exact preimage/concatenation for multi-seed Aviator fairness was not proven from the local bundle/sample."


def extract_hex_from_hash(combined_hash: str, algorithm: str) -> str:
    h = combined_hash.lower().strip()
    if algorithm in ("spribe_sha512_52bit_3pct", "spribe_sha512_52bit_no_edge"):
        # 52 bits = 13 hex chars
        if len(h) < 13:
            raise ValueError("Combined hash too short for 52-bit extraction")
        return h[:13]
    if algorithm == "sha256_first8_hex_dec_mod":
        if len(h) < 8:
            raise ValueError("Combined hash too short for 8-hex extraction")
        return h[:8]
    raise ValueError(f"Unsupported algorithm for hex extraction: {algorithm}")


def hex_to_decimal(hex_value: str) -> int:
    hv = hex_value.strip().lower()
    if hv.startswith("0x"):
        hv = hv[2:]
    if not hv:
        raise ValueError("Hex value is empty")
    if any(c not in "0123456789abcdef" for c in hv):
        raise ValueError("Hex value contains invalid characters")
    return int(hv, 16)


def calculate_multiplier(decimal_value: int, algorithm: str, house_edge_percent: float = 3.0) -> float:
    if algorithm in ("spribe_sha512_52bit_3pct", "spribe_sha512_52bit_no_edge"):
        e = 2 ** 52
        n = decimal_value
        if n >= e:
            return 1.00
        # Standard crash formula: E / (E - n), with house edge applied as multiplier factor.
        edge = 0.0 if algorithm == "spribe_sha512_52bit_no_edge" else (house_edge_percent / 100.0)
        edge = max(0.0, min(edge, 0.20))
        raw = ((1.0 - edge) * e) / (e - n)
        # floor to 2 decimals
        return math.floor(raw * 100.0) / 100.0
    if algorithm == "sha256_first8_hex_dec_mod":
        # Simple demonstrative modulo formula (not Aviator-verified). Kept explicit.
        # Maps to 1.00..100.00 range deterministically.
        bucket = decimal_value % 10000
        return round(1.0 + (bucket / 100.0), 2)
    raise ValueError(f"Unsupported algorithm: {algorithm}")


def verify_commitment(server_seed: Optional[str], server_seed_hash: Optional[str]) -> Optional[bool]:
    if not server_seed_hash:
        return None
    if not server_seed:
        return None
    return sha256_hex(server_seed) == server_seed_hash.strip().lower()


def _auto_select_algorithm(payload: dict[str, Any]) -> tuple[str, str]:
    # Auto-selection is conservative. Only auto-select when the caller supplied a
    # combined hash/hex/decimal that matches the 52-bit Spribe-style shape.
    hex_value = normalize_seed(payload.get("hex_value"))
    decimal_value = normalize_seed(str(payload.get("decimal_value"))) if payload.get("decimal_value") is not None else None
    combined_hash = normalize_seed(payload.get("combined_hash"))
    if hex_value:
        hv = hex_value.lower().replace("0x", "")
        if len(hv) == 13 and all(c in "0123456789abcdef" for c in hv):
            return "spribe_sha512_52bit_3pct", "Auto-selected 52-bit crash formula based on 13-hex input; preimage not independently proven."
    if combined_hash and len(combined_hash) >= 128:
        # SHA-512-sized hash + aviator-like context: prefer 52-bit formula, but mark as assumption.
        return "spribe_sha512_52bit_3pct", "Auto-selected 52-bit SHA-512-style extraction as a plausible Aviator formula; not production-verified."
    return "insufficient_data", "INSUFFICIENT_DATA: could not safely auto-detect a verified algorithm from provided inputs."


def verify_fairness(payload: dict[str, Any]) -> FairnessResult:
    round_id = normalize_seed(payload.get("round_id"))
    server_seed = normalize_seed(payload.get("server_seed"))
    server_seed_hash = normalize_seed(payload.get("server_seed_hash"))
    client_seeds = normalize_client_seeds(payload.get("client_seeds"))
    nonce = payload.get("nonce")
    provided_hash = normalize_seed(payload.get("combined_hash"))
    provided_hex = normalize_seed(payload.get("hex_value"))
    provided_decimal_raw = payload.get("decimal_value")
    recorded_multiplier = payload.get("recorded_multiplier")
    requested_algorithm = normalize_seed(payload.get("algorithm")) or "auto"
    house_edge_percent = float(payload.get("house_edge_percent", 3.0) or 3.0)

    notes: list[str] = []
    commitment_valid = verify_commitment(server_seed, server_seed_hash)
    if server_seed_hash and server_seed:
        notes.append("Server-seed SHA-256 commitment checked.")
    elif server_seed_hash or server_seed:
        notes.append("Commitment check incomplete (need both server_seed and server_seed_hash).")

    algorithm = requested_algorithm
    if algorithm == "auto":
        algorithm, auto_note = _auto_select_algorithm(payload)
        notes.append(auto_note)
    elif algorithm not in SUPPORTED_ALGORITHMS and algorithm != "insufficient_data":
        return FairnessResult(
            round_id, server_seed_hash, commitment_valid, provided_hash, provided_hex,
            str(provided_decimal_raw) if provided_decimal_raw is not None else None,
            None, float(recorded_multiplier) if recorded_multiplier is not None else None,
            None, requested_algorithm, "FAILED",
            f"Unsupported algorithm '{requested_algorithm}'. Supported: {sorted(SUPPORTED_ALGORITHMS)} or auto/insufficient_data."
        )

    combined_hash = provided_hash
    preimage_note = None
    if not combined_hash:
        if server_seed and client_seeds and algorithm == "sha256_first8_hex_dec_mod":
            message, preimage_note = build_combined_seed_message(server_seed, client_seeds, nonce)
            if message:
                combined_hash = sha256_hex(message)
                notes.append(preimage_note)
            else:
                notes.append(preimage_note)
        elif server_seed and client_seeds and algorithm in ("spribe_sha512_52bit_3pct", "spribe_sha512_52bit_no_edge"):
            # Do NOT guess concatenation for Aviator/Spribe-like mode.
            notes.append("INSUFFICIENT_DATA: server/client seeds were provided but Aviator preimage concatenation is not proven; refusing to guess.")
        else:
            notes.append("No combined hash supplied and no safe preimage could be constructed.")

    hex_value = provided_hex
    decimal_value: Optional[int] = None
    calculated_multiplier: Optional[float] = None

    try:
        if decimal_value is None and provided_decimal_raw is not None and str(provided_decimal_raw).strip() != "":
            decimal_value = int(str(provided_decimal_raw).strip())
            if hex_value is None:
                hex_value = format(decimal_value, "x")

        if hex_value is None and combined_hash and algorithm in SUPPORTED_ALGORITHMS:
            hex_value = extract_hex_from_hash(combined_hash, algorithm)
            notes.append("Hex extracted from combined hash using explicit algorithm rule.")

        if decimal_value is None and hex_value is not None:
            decimal_value = hex_to_decimal(hex_value)

        if decimal_value is not None and algorithm in SUPPORTED_ALGORITHMS:
            calculated_multiplier = calculate_multiplier(decimal_value, algorithm, house_edge_percent)
            notes.append(f"Multiplier calculated using {algorithm} (house_edge_percent={house_edge_percent}).")
    except Exception as e:
        notes.append(f"Calculation error: {e}")

    recorded = float(recorded_multiplier) if recorded_multiplier is not None else None
    matches_recorded = None
    if calculated_multiplier is not None and recorded is not None:
        matches_recorded = abs(calculated_multiplier - recorded) < 0.01
        notes.append("Calculated multiplier matches recorded multiplier." if matches_recorded else "Calculated multiplier DOES NOT match recorded multiplier.")

    # Status
    if algorithm == "insufficient_data" or (calculated_multiplier is None and commitment_valid is None):
        status = "INSUFFICIENT_DATA"
    elif calculated_multiplier is None:
        status = "PARTIAL"
    elif recorded is None:
        status = "CALCULATED"
    elif matches_recorded is True:
        status = "VERIFIED"
    elif matches_recorded is False:
        status = "MISMATCH"
    else:
        status = "PARTIAL"

    # Strong warning when using plausible but unproven Aviator path
    if algorithm in ("spribe_sha512_52bit_3pct", "spribe_sha512_52bit_no_edge"):
        notes.append("WARNING: Aviator/Spribe-style formula is plausible for provided sample but not production-verified from this bundle alone.")
    if commitment_valid is False:
        notes.append("Server-seed commitment verification FAILED.")

    return FairnessResult(
        round_id=round_id,
        server_seed_hash=server_seed_hash.lower() if server_seed_hash else None,
        server_seed_commitment_valid=commitment_valid,
        combined_hash=combined_hash.lower() if combined_hash else None,
        hex_value=hex_value.lower().replace("0x", "") if hex_value else None,
        decimal_value=str(decimal_value) if decimal_value is not None else None,
        calculated_multiplier=calculated_multiplier,
        recorded_multiplier=recorded,
        matches_recorded=matches_recorded,
        algorithm=algorithm,
        verification_status=status,
        verification_notes=" ".join(notes).strip(),
    )
