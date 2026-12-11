
from app.services.fairness_verifier import verify_fairness, sha256_hex


def test_sha256_commitment_valid():
    server_seed = "Wmaw8cebUPRHTrDYzOvs8dHFISMcRlwhkO73MEsq"
    commitment = sha256_hex(server_seed)
    res = verify_fairness({
        "server_seed": server_seed,
        "server_seed_hash": commitment,
        "algorithm": "insufficient_data",
    })
    assert res.server_seed_commitment_valid is True


def test_sha256_commitment_invalid():
    res = verify_fairness({
        "server_seed": "secret",
        "server_seed_hash": "0" * 64,
        "algorithm": "insufficient_data",
    })
    assert res.server_seed_commitment_valid is False


def test_spribe_style_multiplier_matches_sample_decimal():
    # Sample from user: decimal 4044265310862848 => 9.51x with 3% edge.
    res = verify_fairness({
        "round_id": "5697476",
        "server_seed": "Wmaw8cebUPRHTrDYzOvs8dHFISMcRlwhkO73MEsq",
        "client_seeds": ["05cd58a4bb9f1964dfb9", "afeabb905240cf1147f8", "326d2b0664554bbef941"],
        "hex_value": "e5e3ce53b3e00",
        "decimal_value": "4044265310862848",
        "recorded_multiplier": 9.51,
        "algorithm": "spribe_sha512_52bit_3pct",
        "house_edge_percent": 3.0,
    })
    assert res.calculated_multiplier == 9.51
    assert res.matches_recorded is True
    assert res.verification_status in ("VERIFIED", "CALCULATED")


def test_invalid_hex():
    res = verify_fairness({
        "hex_value": "zzzz",
        "algorithm": "spribe_sha512_52bit_3pct",
    })
    assert res.calculated_multiplier is None
    assert "invalid" in res.verification_notes.lower() or res.verification_status in ("INSUFFICIENT_DATA", "PARTIAL")


def test_missing_inputs_returns_insufficient_data():
    res = verify_fairness({"algorithm": "auto"})
    assert res.verification_status == "INSUFFICIENT_DATA"


def test_mismatch_recorded_multiplier():
    res = verify_fairness({
        "hex_value": "e5e3ce53b3e00",
        "recorded_multiplier": 2.0,
        "algorithm": "spribe_sha512_52bit_3pct",
        "house_edge_percent": 3.0,
    })
    assert res.calculated_multiplier == 9.51
    assert res.matches_recorded is False
    assert res.verification_status == "MISMATCH"
