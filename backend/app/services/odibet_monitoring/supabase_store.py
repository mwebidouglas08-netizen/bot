"""Trusted worker persistence for sanitized OdiBet monitoring records."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any
from uuid import UUID

from ..supabase_client import SupabaseService
from .notifications import DashboardNotification
from .types import AccountCreditEvidence, CreditVerification, ObservationSource, PromotionEvent


class SupabaseOdiBetStore:
    """Service-role adapter. Instantiate only inside a trusted worker process.

    Client-facing reads must use the user's Supabase JWT and RLS. This adapter
    never accepts browser/session secrets and rejects non-live promotion writes.
    """

    def __init__(self, client: Any | None = None) -> None:
        self.client = client or SupabaseService()

    @staticmethod
    def _owner(owner_id: str) -> str:
        return str(UUID(owner_id))

    def record_live_promotion(self, owner_id: str, event: PromotionEvent) -> bool:
        if event.source != ObservationSource.LIVE_UI:
            raise ValueError("only owner-authorized live UI observations may enter the live promotion store")
        row = {
            "owner_id": self._owner(owner_id),
            "event_id": event.event_id,
            "source_kind": ObservationSource.LIVE_UI.value,
            "promotion_type": event.promotion_type.value,
            "promotion_status": event.status.value,
            "confidence": event.confidence.value,
            "identity_quality": event.identity_quality,
            "display_text": event.display_text[:520],
            "amount_display": (event.amount_display or "")[:80] or None,
            "visible_timestamp": event.visible_timestamp.isoformat() if event.visible_timestamp else None,
            "expires_at": event.expiry_at.isoformat() if event.expiry_at else None,
            "observed_at": event.observed_at.isoformat(),
            "evidence": {"claim_action_taken": False},
        }
        inserted = self.client.insert(
            "odibet_promotion_events", row, on_conflict="owner_id,event_id"
        )
        return inserted is not None

    def enqueue_dashboard_notification(self, owner_id: str, event: PromotionEvent) -> bool:
        if not event.may_notify:
            return False
        owner_id = self._owner(owner_id)
        notification = DashboardNotification(
            owner_id=owner_id,
            event_id=event.event_id,
            channel="dashboard",
            title="Rain promotion detected" if event.promotion_type.value == "rain" else "Free Bet promotion detected",
            body=(
                f"Type: {event.promotion_type.value}; detected: {event.observed_at.isoformat()}; "
                f"visible status: {event.status.value}. This is not a claim or credit confirmation."
            ),
        )
        inserted = self.client.insert(
            "odibet_notifications",
            {
                "owner_id": notification.owner_id,
                "event_id": notification.event_id,
                "channel": notification.channel,
                "delivery_status": notification.status.value,
                "title": notification.title,
                "body": notification.body,
            },
            on_conflict="owner_id,event_id,channel",
        )
        return inserted is not None

    def update_worker_status(self, owner_id: str, status: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "worker_state", "auth_state", "worker_id", "last_heartbeat",
            "last_observed_at", "last_error_code",
        }
        if set(status) - allowed:
            raise ValueError("worker status contains unsupported or sensitive fields")
        if status.get("worker_state") not in {
            "not_configured", "starting", "observing", "reauth_required", "degraded", "stopped"
        }:
            raise ValueError("unsupported worker_state")
        if status.get("auth_state", "unknown") not in {
            "unknown", "valid", "expired", "reauth_required", "blocked"
        }:
            raise ValueError("unsupported auth_state")
        row = {"owner_id": self._owner(owner_id), **status}
        if row.get("worker_id"):
            row["worker_id"] = str(UUID(str(row["worker_id"])))
        for field in ("last_heartbeat", "last_observed_at"):
            value = row.get(field)
            if value is not None:
                if isinstance(value, datetime):
                    row[field] = value.isoformat()
                else:
                    row[field] = datetime.fromisoformat(str(value).replace("Z", "+00:00")).isoformat()
        if row.get("last_error_code"):
            code = str(row["last_error_code"]).lower()
            if not re.fullmatch(r"[a-z0-9_.-]{1,80}", code):
                raise ValueError("last_error_code must be a short non-sensitive code")
            row["last_error_code"] = code
        return self.client.upsert("odibet_worker_status", row, on_conflict="owner_id")

    def record_credit_verification(
        self,
        owner_id: str,
        event_id: str,
        evidence: AccountCreditEvidence,
        verification: CreditVerification,
    ) -> bool:
        if (
            evidence.source != ObservationSource.LIVE_UI
            or not verification.confirmed
            or evidence.value_type.strip().lower() not in {"free_bet", "free bet", "free_bets"}
            or not evidence.entry_id
            or evidence.amount is None
            or evidence.amount <= 0
            or not evidence.currency
            or verification.status not in {"credit_confirmed_available", "credit_confirmed_expired"}
        ):
            return False
        entry_hash = hashlib.sha256((evidence.entry_id or "").encode("utf-8")).hexdigest()
        verification_id = hashlib.sha256(
            f"{event_id}:{entry_hash}:{verification.status}:{verification.amount}:{verification.currency}".encode("utf-8")
        ).hexdigest()
        inserted = self.client.insert(
            "odibet_credit_verifications",
            {
                "owner_id": self._owner(owner_id),
                "event_id": event_id,
                "verification_id": verification_id,
                "evidence_source": "live_ui",
                "verification_status": verification.status,
                "value_type": "free_bet",
                "amount": str(verification.amount),
                "currency": verification.currency,
                "account_entry_id_hash": entry_hash,
                "expires_at": verification.expires_at.isoformat() if verification.expires_at else None,
                "observed_at": verification.observed_at.isoformat(),
                "evidence": {"account_entry_visible": True},
            },
            on_conflict="owner_id,verification_id",
        )
        return inserted is not None
