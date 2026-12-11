"""Trusted worker-side write helpers for the normalized Supabase schema."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
import hashlib
import json

from .supabase_client import SupabaseService


def parse_timestamp(value: str | datetime | None) -> str | None:
    if value is None:
        return None
    dt = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


class SupabaseWorkerStore:
    def __init__(self, client: SupabaseService | None = None):
        self.client = client or SupabaseService()

    def ingest_round(self, *, external_round_id: str, multiplier: Any, status: str, source_type: str,
                     source_timestamp: str | datetime | None = None, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
        external_round_id = str(external_round_id).strip()
        if not 1 <= len(external_round_id) <= 128:
            raise ValueError("external_round_id must be 1-128 characters")
        try:
            normalized = Decimal(str(multiplier)) if multiplier is not None else None
        except (InvalidOperation, ValueError):
            raise ValueError("multiplier must be a valid decimal")
        if normalized is not None and normalized < 1:
            raise ValueError("multiplier must be at least 1")
        if status not in {"bet", "run", "end", "completed", "unknown"}:
            raise ValueError("unsupported round status")
        if source_type not in {"authorized_live", "historical_import", "simulation", "unknown"}:
            raise ValueError("unsupported source_type")
        row = {
            "external_round_id": external_round_id,
            "crash_multiplier": str(normalized) if normalized is not None else None,
            "round_status": status,
            "source_type": source_type,
            "source_timestamp": parse_timestamp(source_timestamp),
            "payload": payload or {},
        }
        # The unique external ID makes replays safe; duplicate payloads are ignored.
        return self.client.insert("rounds", row, on_conflict="external_round_id")

    def record_event(self, *, event_type: str, payload: dict[str, Any], source_type: str,
                     external_event_id: str | None = None, round_id: str | None = None) -> dict[str, Any] | None:
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
        event_id = external_event_id or hashlib.sha256(f"{event_type}:{round_id or ''}:{serialized}".encode()).hexdigest()
        return self.client.insert("monitoring_events", {
            "event_id": event_id,
            "event_type": event_type,
            "round_id": round_id,
            "event_payload": payload,
            "source_type": source_type,
        }, on_conflict="event_id")
