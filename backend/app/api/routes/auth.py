
from __future__ import annotations

import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ...database import get_db
from ...models.models import ApplicationUser, AuditLog
from ...schemas.common import LoginRequest, TokenResponse
from ...security.auth import verify_password, create_access_token, get_current_user
from ...config import get_settings

router = APIRouter()


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    settings = get_settings()
    if settings.supabase_url and settings.supabase_anon_key:
        raise HTTPException(status_code=410, detail="Use Supabase Auth for sign-in; legacy password login is disabled")
    if settings.app_env.lower() == "production":
        raise HTTPException(status_code=503, detail="Supabase Auth must be configured before sign-in is available")
    user = db.query(ApplicationUser).filter(ApplicationUser.username == payload.username, ApplicationUser.is_active == True).first()  # noqa: E712
    if not user or not verify_password(payload.password, user.password_hash):
        db.add(AuditLog(actor=payload.username, action="login_failed", target="auth", detail_json=json.dumps({"reason": "invalid_credentials"})))
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_access_token(user.username, user.role)
    db.add(AuditLog(actor=user.username, action="login_success", target="auth", detail_json=json.dumps({})))
    db.commit()
    return TokenResponse(access_token=token, username=user.username, role=user.role)


@router.get("/auth/me")
def me(user: dict = Depends(get_current_user)):
    return user
