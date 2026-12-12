import os
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "sqlite:///./data/test_odibet_api.db")
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-password-123")
os.environ.setdefault("SECRET_KEY", "test-secret-with-at-least-32-characters")
os.environ.setdefault("APP_ENV", "test")

from app.config import get_settings
get_settings.cache_clear()
from app.database import Base, engine, SessionLocal
from app.main import app
from app.models.models import ApplicationUser
from app.security.auth import hash_password

Base.metadata.create_all(bind=engine)
db = SessionLocal()
try:
    if not db.query(ApplicationUser).filter(ApplicationUser.username == "admin").first():
        db.add(ApplicationUser(username="admin", password_hash=hash_password("test-password-123"), role="admin", is_active=True))
        db.commit()
finally:
    db.close()

client = TestClient(app)


def auth_headers():
    r = client.post("/api/auth/login", json={"username": "admin", "password": "test-password-123"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_odibet_status_requires_auth():
    r = client.get("/api/odibet/status")
    assert r.status_code == 401


def test_odibet_status_returns_safe_not_connected_for_legacy_auth():
    r = client.get("/api/odibet/status", headers=auth_headers())
    assert r.status_code == 200
    body = r.json()
    assert body["configured"] is False
    assert body["status"] in {"not_connected", "not_configured"}
    assert body["claim_automation_enabled"] is False
    assert body["real_money_betting_enabled"] is False


def test_odibet_observation_requires_worker_token():
    r = client.post("/api/odibet/observations", json={"text": "Rain has been dropped"})
    assert r.status_code == 503


def test_odibet_heartbeat_rejects_bad_token(monkeypatch):
    monkeypatch.setenv("ODIBET_WORKER_TOKEN", "secret-token")
    get_settings.cache_clear()
    r = client.post("/api/odibet/worker/heartbeat", json={"worker_state": "observing"}, headers={"X-Odibet-Worker-Token": "wrong"})
    assert r.status_code == 401
    get_settings.cache_clear()
