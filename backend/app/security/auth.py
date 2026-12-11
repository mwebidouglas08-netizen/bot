
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
import hashlib
import hmac
import secrets
import base64
import json
import urllib.error
import urllib.request
from urllib.parse import quote

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..config import get_settings
from ..database import SessionLocal
from ..models.models import ApplicationUser, AuditLog

bearer_scheme = HTTPBearer(auto_error=False)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _b64d(data: str) -> bytes:
    pad = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + pad)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, digest = stored.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations))
        return hmac.compare_digest(_b64(dk), digest)
    except Exception:
        return False


def create_access_token(subject: str, role: str) -> str:
    settings = get_settings()
    if settings.app_env.lower() == "production" and len(settings.secret_key.encode("utf-8")) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Application authentication is not configured securely")
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    settings = get_settings()
    if settings.app_env.lower() == "production" and len(settings.secret_key.encode("utf-8")) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Application authentication is not configured securely")
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])


def ensure_admin_user() -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        user = db.query(ApplicationUser).filter(ApplicationUser.username == settings.admin_username).first()
        if not user:
            user = ApplicationUser(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
                role="admin",
                is_active=True,
            )
            db.add(user)
            db.add(AuditLog(actor="system", action="bootstrap_admin", target=settings.admin_username, detail_json=json.dumps({"created": True})))
            db.commit()
    finally:
        db.close()


def _validate_supabase_access_token(token: str, base_url: str, anon_key: str) -> dict:
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/auth/v1/user",
        headers={"apikey": anon_key, "Authorization": f"Bearer {token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            user = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Supabase session") from None
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service is unavailable") from None
    except Exception:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication service is unavailable") from None
    user_id = user.get("id")
    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Supabase session")
    # Never trust app_metadata/user_metadata roles or browser-supplied claims.
    # Read the server-maintained profile role using the same user JWT, so Postgres
    # RLS scopes this lookup to the authenticated user's own profile.
    role = "user"
    profile_request = urllib.request.Request(
        f"{base_url.rstrip('/')}/rest/v1/profiles?id=eq.{quote(user_id, safe='')}&select=role",
        headers={"apikey": anon_key, "Authorization": f"Bearer {token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(profile_request, timeout=5) as response:
            profiles = json.loads(response.read().decode("utf-8"))
        if isinstance(profiles, list) and profiles and profiles[0].get("role") in {"user", "operator", "admin"}:
            role = profiles[0]["role"]
    except Exception:
        # Authentication remains valid, but privilege elevation fails closed.
        pass
    return {"username": user.get("email") or user_id, "role": role, "user_id": user_id, "auth_provider": "supabase"}


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)) -> dict:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
    token = credentials.credentials
    settings = get_settings()
    if settings.supabase_url and settings.supabase_anon_key:
        return _validate_supabase_access_token(token, settings.supabase_url, settings.supabase_anon_key)
    if settings.app_env.lower() == "production":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase authentication is not configured")
    try:
        payload = decode_token(token)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    username = payload.get("sub")
    role = payload.get("role")
    if not username:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    return {"username": username, "role": role}


def get_authenticated_user_context(credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)) -> dict:
    """Return a verified user plus their bearer token for RLS-scoped PostgREST calls.

    The token is only used inside trusted server handlers and must never be included
    in an API response or application log.
    """
    user = get_current_user(credentials)
    return {**user, "access_token": credentials.credentials if credentials else None}


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin role required")
    return user
