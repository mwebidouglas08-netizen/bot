from app.services.fairness_verifier import verify_fairness, sha256_hex


def test_matching_sha256_commitment_is_not_crash_outcome_verification():
    seed = "example-revealed-seed"
    result = verify_fairness({
        "round_id": "round-1",
        "server_seed": seed,
        "server_seed_hash": sha256_hex(seed),
        "hex_value": "e5e3ce53b3e00",
        "decimal_value": "4044265310862848",
        "recorded_multiplier": 9.51,
        "algorithm": "spribe_sha512_52bit_3pct",
    })

    assert result.server_seed_commitment_valid is True
    assert result.verification_status == "INSUFFICIENT_DATA"
    assert result.calculated_multiplier is None
    assert result.matches_recorded is None
    assert "commitment equality" in result.verification_notes.lower()


def test_mismatching_seed_commitment_fails_commitment_check_only():
    result = verify_fairness({
        "server_seed": "example-revealed-seed",
        "server_seed_hash": "0" * 64,
        "algorithm": "insufficient_data",
    })

    assert result.server_seed_commitment_valid is False
    assert result.verification_status == "FAILED"
    assert result.calculated_multiplier is None


def test_caller_supplied_hex_does_not_prove_multiplier():
    result = verify_fairness({
        "hex_value": "e5e3ce53b3e00",
        "decimal_value": "4044265310862848",
        "recorded_multiplier": 9.51,
        "algorithm": "spribe_sha512_52bit_3pct",
    })

    assert result.calculated_multiplier is None
    assert result.matches_recorded is None
    assert result.verification_status == "INSUFFICIENT_DATA"


def test_empty_evidence_returns_insufficient_data():
    result = verify_fairness({"algorithm": "auto"})
    assert result.verification_status == "INSUFFICIENT_DATA"
