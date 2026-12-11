import os
os.environ["DATABASE_URL"] = "sqlite:///./data/test_dbg2.db"
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test-password-123"
os.environ["SECRET_KEY"] = "test-secret"

from app.config import get_settings
get_settings.cache_clear()
from app.database import Base, engine, SessionLocal
from app.security.auth import ensure_admin_user
from app.models.models import ApplicationUser

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
ensure_admin_user()
db = SessionLocal()
users = db.query(ApplicationUser).all()
print('users', [(u.username, u.role) for u in users])
db.close()
