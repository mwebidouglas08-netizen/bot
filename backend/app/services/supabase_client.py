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


class SupabaseUserClient:
    """PostgREST client that forwards the verified end-user JWT so RLS applies."""

    def __init__(self, access_token: str, url: str | None = None, anon_key: str | None = None, timeout: float = 10.0):
        self.url = (url or os.getenv("SUPABASE_URL", "")).rstrip("/")
        self.key = anon_key or os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY") or os.getenv("SUPABASE_ANON_KEY", "")
        self.access_token = access_token
        self.timeout = timeout
        if not self.url or not self.key or not self.access_token:
            raise SupabaseNotConfigured("Supabase URL, publishable key, and authenticated user token are required")

    def _headers(self, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.key,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def select(self, table: str, filters: dict[str, str], *, columns: str = "*") -> list[dict[str, Any]]:
        if not table.replace("_", "").isalnum():
            raise ValueError("Invalid table name")
        query = {"select": columns, **filters}
        response = httpx.get(
            f"{self.url}/rest/v1/{table}",
            params=query,
            headers=self._headers(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError("Supabase returned an unexpected list response")
        return data

    def upsert(self, table: str, row: dict[str, Any], *, on_conflict: str) -> list[dict[str, Any]]:
        if not table.replace("_", "").isalnum() or not on_conflict.replace("_", "").isalnum():
            raise ValueError("Invalid table or conflict column")
        response = httpx.post(
            f"{self.url}/rest/v1/{table}",
            params={"on_conflict": on_conflict},
            json=row,
            headers=self._headers("resolution=merge-duplicates,return=representation"),
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError("Supabase returned an unexpected upsert response")
        return data

    def insert(self, table: str, row: dict[str, Any]) -> list[dict[str, Any]]:
        if not table.replace("_", "").isalnum():
            raise ValueError("Invalid table name")
        response = httpx.post(
            f"{self.url}/rest/v1/{table}",
            json=row,
            headers=self._headers("return=representation"),
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError("Supabase returned an unexpected insert response")
        return data

    def rpc(self, function: str, payload: dict[str, Any]) -> Any:
        if not function.replace("_", "").isalnum():
            raise ValueError("Invalid RPC function name")
        response = httpx.post(
            f"{self.url}/rest/v1/rpc/{function}",
            json=payload,
            headers=self._headers(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        if not response.content:
            return None
        return response.json()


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

    def select(self, table: str, filters: dict[str, str], *, columns: str = "*") -> list[dict[str, Any]]:
        if not table.replace("_", "").isalnum():
            raise ValueError("Invalid table name")
        selected_columns = columns.split(",")
        if columns != "*" and any(not column.strip().replace("_", "").isalnum() for column in selected_columns):
            raise ValueError("Invalid selected column")
        if any(not key.replace("_", "").isalnum() or not isinstance(value, str) or len(value) > 500 for key, value in filters.items()):
            raise ValueError("Invalid query filter")
        response = httpx.get(
            f"{self.url}/rest/v1/{table}",
            params={"select": columns, **filters},
            headers=self._headers(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            raise RuntimeError("Supabase returned an unexpected select response")
        return data

    def insert(self, table: str, row: dict[str, Any], *, on_conflict: str | None = None) -> dict[str, Any] | None:
        if not table.replace("_", "").isalnum():
            raise ValueError("Invalid table name")
        query = f"?on_conflict={quote(on_conflict, safe=',')}" if on_conflict else ""
        response = httpx.post(f"{self.url}/rest/v1/{table}{query}", json=row,
                              headers=self._headers("resolution=ignore-duplicates,return=representation"), timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        return data[0] if data else None

    def upsert(self, table: str, row: dict[str, Any], *, on_conflict: str) -> dict[str, Any] | None:
        if not table.replace("_", "").isalnum():
            raise ValueError("Invalid table name")
        conflict_columns = [column.strip() for column in on_conflict.split(",")]
        if not conflict_columns or any(not column.replace("_", "").isalnum() for column in conflict_columns):
            raise ValueError("Invalid conflict column")
        query = f"?on_conflict={quote(','.join(conflict_columns), safe=',')}"
        response = httpx.post(
            f"{self.url}/rest/v1/{table}{query}",
            json=row,
            headers=self._headers("resolution=merge-duplicates,return=representation"),
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data[0] if data else None

    def rpc(self, function: str, payload: dict[str, Any]) -> Any:
        if not function.replace("_", "").isalnum():
            raise ValueError("Invalid RPC function name")
        response = httpx.post(
            f"{self.url}/rest/v1/rpc/{function}",
            json=payload,
            headers=self._headers(),
            timeout=self.timeout,
        )
        response.raise_for_status()
        if not response.content:
            return None
        return response.json()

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
