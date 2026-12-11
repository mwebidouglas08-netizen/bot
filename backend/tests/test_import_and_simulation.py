import os
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./data/test_import.db"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test-password-123"
os.environ["SECRET_KEY"] = "test-secret-with-at-least-32-characters"
from app.config import get_settings
get_settings.cache_clear()
from app.main import app
from app.database import Base, engine, SessionLocal
from app.security.auth import hash_password
from app.models.models import ApplicationUser

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
client = TestClient(app)


def auth():
    db = SessionLocal()
    try:
        user = db.query(ApplicationUser).filter(ApplicationUser.username == "admin").first()
        if not user:
            db.add(ApplicationUser(username="admin", password_hash=hash_password("test-password-123"), role="admin", is_active=True))
            db.commit()
    finally:
        db.close()
    r = client.post("/api/auth/login", json={"username": "admin", "password": "test-password-123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_import_schema_public():
    r = client.get("/api/rounds/import/schema")
    assert r.status_code == 200
    body = r.json()
    assert "csv" in body["formats"]
    assert "json" in body["formats"]


def test_csv_file_import_dedupes_and_reports():
    h = auth()
    csv = b"round_id,multiplier,timestamp,source\nr100,1.10,2026-01-01T00:00:00Z,historical_import\nr101,2.00,2026-01-01T00:01:00Z,historical_import\nr100,9.99,2026-01-01T00:00:00Z,historical_import\n"
    r = client.post("/api/rounds/import/file?source=historical_import", files={"file": ("rounds.csv", csv, "text/csv")}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["received"] == 3
    assert body["imported"] == 2
    assert body["duplicates"] == 1
    assert body["rejected"] == 0


def test_json_import_rejects_missing_multiplier_for_completed_and_keeps_duplicate():
    h = auth()
    r = client.post("/api/rounds/import", json=[
        {"round_id": "r200", "multiplier": 1.5, "timestamp": "2026-01-02T00:00:00Z", "source": "historical_import"},
        {"round_id": "r201", "status": "completed", "timestamp": "2026-01-02T00:01:00Z", "source": "historical_import"},
        {"round_id": "r200", "multiplier": 1.5, "timestamp": "2026-01-02T00:00:00Z", "source": "historical_import"},
    ], headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["imported"] == 1
    assert body["rejected"] == 1
    assert body["duplicates"] == 1


def test_simulation_requires_stored_data_and_uses_it():
    h = auth()
    # Use a distinct source so this test is isolated from other imports in this module.
    client.post("/api/rounds/import", json=[
        {"round_id": "s1", "multiplier": 1.20, "timestamp": "2026-01-03T00:00:00Z", "source": "authorized_live"},
        {"round_id": "s2", "multiplier": 2.10, "timestamp": "2026-01-03T00:01:00Z", "source": "authorized_live"},
        {"round_id": "s3", "multiplier": 1.01, "timestamp": "2026-01-03T00:02:00Z", "source": "authorized_live"},
    ], headers=h)
    r = client.post("/api/strategies/simulate", json={
        "strategy": {"name": "t", "base_stake": 1, "cashout_target": 1.5, "max_rounds": 10, "stop_loss": 50, "max_exposure": 100},
        "round_count": 10, "source": "stored", "source_filter": "authorized_live", "starting_bankroll": 100, "save_session": False
    }, headers=h)
    assert r.status_code == 200, r.text
    summary = r.json()["summary"]
    assert summary["rounds_simulated"] == 3
    assert summary["dataset"]["source"] == "stored"
    assert summary["dataset"]["row_count"] == 3
    assert summary["dataset"]["source_filter"] == "authorized_live"


def test_generated_source_is_rejected():
    h = auth()
    r = client.post("/api/strategies/simulate", json={
        "strategy": {"name": "t", "base_stake": 1, "cashout_target": 1.5},
        "round_count": 10, "source": "generated", "starting_bankroll": 100, "save_session": False
    }, headers=h)
    assert r.status_code == 422
