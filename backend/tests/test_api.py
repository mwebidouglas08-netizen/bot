
import os
import json
from fastapi.testclient import TestClient

# Use isolated sqlite DB for tests before importing app
os.environ["DATABASE_URL"] = "sqlite:///./data/test_api.db"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test-password-123"
os.environ["SECRET_KEY"] = "test-secret-with-at-least-32-characters"

from app.config import get_settings
get_settings.cache_clear()

from app.main import app  # noqa: E402
from app.database import Base, engine, SessionLocal
from app.security.auth import hash_password
from app.models.models import ApplicationUser

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

client = TestClient(app)

def ensure_test_admin():
    db = SessionLocal()
    try:
        user = db.query(ApplicationUser).filter(ApplicationUser.username == "admin").first()
        if not user:
            user = ApplicationUser(username="admin", password_hash=hash_password("test-password-123"), role="admin", is_active=True)
            db.add(user)
            db.commit()
        else:
            user.password_hash = hash_password("test-password-123")
            user.is_active = True
            db.commit()
    finally:
        db.close()

ensure_test_admin()


def login():
    ensure_test_admin()
    r = client.post("/api/auth/login", json={"username": "admin", "password": "test-password-123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def auth():
    return {"Authorization": f"Bearer {login()}"}


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["real_money_enabled"] is False


def test_login_and_import_rounds_and_list():
    token_headers = auth()
    payload = [
        {"round_id": "r1", "multiplier": 1.23, "status": "completed", "source": "imported"},
        {"round_id": "r2", "multiplier": 9.51, "status": "completed", "source": "imported"},
    ]
    r = client.post("/api/rounds/import", json=payload, headers=token_headers)
    assert r.status_code == 200, r.text
    r2 = client.get("/api/rounds")
    assert r2.status_code == 200
    ids = [x["round_id"] for x in r2.json()]
    assert "r1" in ids and "r2" in ids

    filtered = client.get("/api/rounds?search=r1&limit=10&offset=0")
    assert filtered.status_code == 200
    assert [row["round_id"] for row in filtered.json()] == ["r1"]
    assert filtered.headers["x-total-count"] == "1"


def test_import_rejects_non_admin_and_invalid_historical_rows():
    from app.models.models import ApplicationUser

    db = SessionLocal()
    try:
        db.query(ApplicationUser).filter(ApplicationUser.username == "reader").delete()
        db.add(ApplicationUser(username="reader", password_hash=hash_password("reader-test-password"), role="viewer", is_active=True))
        db.commit()
    finally:
        db.close()
    login_response = client.post("/api/auth/login", json={"username": "reader", "password": "reader-test-password"})
    assert login_response.status_code == 200
    reader_headers = {"Authorization": f"Bearer {login_response.json()['access_token']}"}
    denied = client.post("/api/rounds/import", json=[{"round_id": "reader-cannot-import", "multiplier": 2}], headers=reader_headers)
    assert denied.status_code == 403

    token_headers = auth()
    for record in (
        {"round_id": "bad-multiplier", "multiplier": 0.99, "status": "completed"},
        {"round_id": "missing-end-multiplier", "status": "end"},
        {"round_id": "bad-round-id!", "multiplier": 2, "status": "completed"},
    ):
        invalid = client.post("/api/rounds/import", json=[record], headers=token_headers)
        assert invalid.status_code == 422, invalid.text

    future = client.post("/api/rounds/import", json=[{
        "round_id": "future-round", "multiplier": 2, "timestamp": "2099-01-01T00:00:00Z", "status": "completed"
    }], headers=token_headers)
    assert future.status_code == 422
    assert "future" in future.json()["detail"]["errors"][0]["error"]


def test_fairness_statuses_do_not_claim_unsupported_outcome_verification():
    from app.services.fairness_verifier import sha256_hex, verify_fairness

    failed = verify_fairness({"round_id": "commitment-mismatch", "server_seed": "seed", "server_seed_hash": "0" * 64})
    assert failed.verification_status == "FAILED"
    assert failed.server_seed_commitment_valid is False

    matching_commitment = verify_fairness({"round_id": "commitment-only", "server_seed": "seed", "server_seed_hash": sha256_hex("seed")})
    assert matching_commitment.verification_status == "INSUFFICIENT_DATA"
    assert matching_commitment.server_seed_commitment_valid is True
    assert matching_commitment.calculated_multiplier is None

    absent_evidence = verify_fairness({"round_id": "no-evidence"})
    assert absent_evidence.verification_status == "INSUFFICIENT_DATA"


def test_fairness_verify_endpoint_requires_auth_and_returns_insufficient_data():


    # unauthenticated
    r = client.post("/api/fairness/verify", json={"round_id":"1","server_seed":"s","server_seed_hash":"x"})
    assert r.status_code == 401

    token_headers = auth()
    r = client.post("/api/fairness/verify", json={
        "round_id": "5697476",
        "server_seed": "Wmaw8cebUPRHTrDYzOvs8dHFISMcRlwhkO73MEsq",
        "client_seeds": ["05cd58a4bb9f1964dfb9","afeabb905240cf1147f8","326d2b0664554bbef941"],
        "hex_value": "e5e3ce53b3e00",
        "decimal_value": "4044265310862848",
        "recorded_multiplier": 9.51,
        "algorithm": "spribe_sha512_52bit_3pct",
        "house_edge_percent": 3.0,
    }, headers=token_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["calculated_multiplier"] is None
    assert body["matches_recorded"] is None
    assert body["verification_status"] == "INSUFFICIENT_DATA"


def test_simulation_endpoint():
    token_headers = auth()
    r = client.post("/api/strategies/simulate", json={
        "strategy": {"name": "test", "base_stake": 1, "cashout_target": 1.5, "max_rounds": 10, "stop_loss": 50, "max_exposure": 100},
        "rounds": [1.1, 2.0, 1.01, 1.7, 3.0, 1.2, 1.6, 1.0, 2.2, 1.4],
        "source": "provided",
        "starting_bankroll": 100,
        "save_session": False
    }, headers=token_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["summary"]["bets_placed"] > 0
    assert "disclaimer" in body["summary"]


def test_stored_simulation_never_falls_back_to_generated_data():
    from app.models.models import Round

    db = SessionLocal()
    try:
        db.query(Round).delete()
        db.commit()
    finally:
        db.close()

    response = client.post("/api/strategies/simulate", json={
        "strategy": {"name": "history-only", "base_stake": 1, "cashout_target": 1.5},
        "source": "stored",
        "round_count": 10,
        "save_session": False,
    }, headers=auth())
    assert response.status_code == 409
    assert "No historical rounds" in response.json()["detail"]
