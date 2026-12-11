import os, json
os.environ["DATABASE_URL"] = "sqlite:///./data/test_dbg.db"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test-password-123"
os.environ["SECRET_KEY"] = "test-secret"

# clear cached settings
from app.config import get_settings
get_settings.cache_clear()

from fastapi.testclient import TestClient
from app.main import app
from app.database import Base, engine, SessionLocal
from app.models.models import ApplicationUser

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
client = TestClient(app)
# after startup
db = SessionLocal()
users = db.query(ApplicationUser).all()
print('users', [(u.username, u.role, u.is_active) for u in users])
db.close()

r = client.post('/api/auth/login', json={'username':'admin','password':'test-password-123'})
print(r.status_code, r.text[:300])
