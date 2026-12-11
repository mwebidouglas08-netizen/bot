"""Optional Supabase Auth dependency for routes migrating from legacy admin JWT auth."""
from __future__ import annotations

from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..services.supabase_client import SupabaseNotConfigured, SupabaseService

_bearer = HTTPBearer(auto_error=False)


def require_supabase_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer)) -> dict:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Supabase access token required")
    try:
        user = SupabaseService().get_user(credentials.credentials)
    except SupabaseNotConfigured as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    except Exception:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Auth validation unavailable")
    if not user or not user.get("id"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired Supabase session")
    return {"id": user["id"], "email": user.get("email"), "role": user.get("role", "authenticated")}
