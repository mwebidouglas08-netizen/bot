"""Small server-only Supabase PostgREST client.

It intentionally requires a service credential and must never be imported by frontend code.
The worker/API should still fail closed when Supabase is not configured.
"""
from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx


class SupabaseNotConfigured(RuntimeError):
    pass


class SupabaseService:
    def __init__(self, url: str | None = None, service_key: str | None = None, timeout: float = 10.0):
        self.url = (url or os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.key = service_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        self.timeout = timeout
        if not self.url or not self.key:
            raise SupabaseNotConfigured("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for trusted Supabase operations")

    def _headers(self, prefer: str | None = None) -> dict[str, str]:
        headers = {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def insert(self, table: str, row: dict[str, Any], *, on_conflict: str | None = None) -> dict[str, Any] | None:
        if not table.replace("_", "").isalnum():
            raise ValueError("Invalid table name")
        query = f"?on_conflict={quote(on_conflict, safe=',')}" if on_conflict else ""
        response = httpx.post(f"{self.url}/rest/v1/{table}{query}", json=row,
                              headers=self._headers("resolution=ignore-duplicates,return=representation"), timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        return data[0] if data else None

    def get_user(self, access_token: str) -> dict[str, Any] | None:
        """Validate a Supabase access token with Auth; never trust decoded claims alone."""
        anon_key = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY") or os.getenv("SUPABASE_ANON_KEY", "")
        if not anon_key:
            raise SupabaseNotConfigured("SUPABASE_ANON_KEY is required to validate user sessions")
        response = httpx.get(f"{self.url}/auth/v1/user", headers={"apikey": anon_key, "Authorization": f"Bearer {access_token}"}, timeout=self.timeout)
        if response.status_code == 401:
            return None
        response.raise_for_status()
        return response.json()
