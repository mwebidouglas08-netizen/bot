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
        owner = row["owner_id"]
        existing = self.client.select(
            "odibet_promotion_events",
            {"owner_id": f"eq.{owner}", "event_id": f"eq.{event.event_id}"},
            columns="promotion_status",
        )
        if not existing:
            inserted = self.client.insert(
                "odibet_promotion_events", row, on_conflict="owner_id,event_id"
            )
            if inserted is None:
                # A concurrent observer may have won the unique insert race.
                # Treat as duplicate; the next observation will reconcile state.
                return False
            self.record_state_change(
                owner, event.event_id, None, event.status.value,
                ObservationSource.LIVE_UI.value, event.observed_at,
            )
            return True
        previous_status = str(existing[0].get("promotion_status", "unknown"))
        if previous_status == event.status.value:
            return False
        self.client.upsert(
            "odibet_promotion_events", row, on_conflict="owner_id,event_id"
        )
        self.record_state_change(
            owner, event.event_id, previous_status, event.status.value,
            ObservationSource.LIVE_UI.value, event.observed_at,
        )
        return False

    def enqueue_dashboard_notification(self, owner_id: str, event: PromotionEvent) -> bool:
        return self.enqueue_notification(owner_id, event, "dashboard")

    def enqueue_notification(self, owner_id: str, event: PromotionEvent, channel: str) -> bool:
        if not event.may_notify or channel not in {"dashboard", "telegram"}:
            return False
        owner_id = self._owner(owner_id)
        title = "Rain promotion detected" if event.promotion_type.value == "rain" else "Free Bet promotion detected"
        details = [
            f"Type: {event.promotion_type.value}",
            f"Detected: {event.observed_at.isoformat()}",
            f"Availability: {event.status.value}",
            f"Event ID: {event.event_id}",
        ]
        if event.amount_display:
            details.append(f"Visible amount: {event.amount_display}")
        details.append("Announcement only; not a claim or account-credit confirmation.")
        inserted = self.client.insert(
            "odibet_notifications",
            {
                "owner_id": owner_id,
                "event_id": event.event_id,
                "channel": channel,
                "delivery_status": "queued",
                "title": title,
                "body": "; ".join(details)[:600],
            },
            on_conflict="owner_id,event_id,channel",
        )
        return inserted is not None

    def get_monitor_configuration(self, owner_id: str) -> dict[str, Any] | None:
        rows = self.client.select(
            "odibet_monitor_configurations",
            {"owner_id": f"eq.{self._owner(owner_id)}"},
            columns="monitor_enabled,observation_authorized,cloud_session_authorized,notification_channels",
        )
        return rows[0] if rows else None

    def try_acquire_worker_lease(self, owner_id: str, worker_id: str, lease_seconds: int = 90) -> bool:
        if not 30 <= lease_seconds <= 300:
            raise ValueError("lease_seconds must be between 30 and 300")
        result = self.client.rpc("try_acquire_odibet_worker_lease", {
            "p_owner_id": self._owner(owner_id),
            "p_worker_id": str(UUID(worker_id)),
            "p_lease_seconds": lease_seconds,
        })
        return result is True

    def release_worker_lease(self, owner_id: str, worker_id: str) -> bool:
        result = self.client.rpc("release_odibet_worker_lease", {
            "p_owner_id": self._owner(owner_id),
            "p_worker_id": str(UUID(worker_id)),
        })
        return result is True

    def claim_telegram_notifications(self, worker_id: str, limit: int = 10) -> list[dict[str, Any]]:
        result = self.client.rpc("claim_odibet_notifications", {
            "p_worker_id": str(UUID(worker_id)), "p_limit": min(max(int(limit), 1), 25),
        })
        if not isinstance(result, list):
            raise RuntimeError("notification claim RPC returned an unexpected response")
        return result

    def finish_telegram_notification(
        self, notification_id: str, worker_id: str, *, delivered: bool,
        error_code: str | None = None, retry_seconds: int = 60,
    ) -> bool:
        if error_code is not None and not re.fullmatch(r"[a-z0-9_.-]{1,80}", error_code):
            raise ValueError("error_code must be a short non-sensitive code")
        result = self.client.rpc("finish_odibet_notification", {
            "p_notification_id": str(UUID(notification_id)),
            "p_worker_id": str(UUID(worker_id)),
            "p_delivered": bool(delivered),
            "p_error_code": error_code,
            "p_retry_seconds": min(max(int(retry_seconds), 5), 3600),
        })
        return result is True

    def record_monitoring_error(
        self, owner_id: str, worker_id: str, error_code: str, category: str,
    ) -> None:
        if category not in {"browser", "authentication", "network", "database", "notification", "configuration", "unknown"}:
            raise ValueError("unsupported error category")
        code = error_code.lower()
        if not re.fullmatch(r"[a-z0-9_.-]{1,80}", code):
            raise ValueError("error_code must be a short non-sensitive code")
        self.client.insert("odibet_monitoring_errors", {
            "owner_id": self._owner(owner_id),
            "worker_id": str(UUID(worker_id)),
            "error_code": code,
            "error_category": category,
        })

    def record_audit_event(
        self, owner_id: str, event_code: str, *, actor_kind: str = "worker",
        event_id: str | None = None, details: dict[str, Any] | None = None,
    ) -> None:
        allowed_codes = {
            "monitor_started", "monitor_stopped", "lease_acquired", "lease_lost",
            "reauth_required", "promotion_detected", "notification_queued",
            "notification_delivered", "notification_failed", "credit_confirmed",
            "owner_state_confirmed",
        }
        if event_code not in allowed_codes or actor_kind not in {"worker", "owner", "operator", "system"}:
            raise ValueError("unsupported audit event")
        if details and set(details) - {"promotion_type", "status", "channel", "error_code", "confidence"}:
            raise ValueError("audit details contain unsupported or sensitive fields")
        self.client.insert("odibet_audit_events", {
            "owner_id": self._owner(owner_id),
            "event_code": event_code,
            "actor_kind": actor_kind,
            "event_id": event_id,
            "details": details or {},
        })

    def record_state_change(
        self, owner_id: str, event_id: str, previous_status: str | None,
        new_status: str, source_kind: str, observed_at: datetime,
        evidence_summary: str = "",
    ) -> None:
        allowed = {"announced", "available", "claimed", "expired", "unavailable", "unknown"}
        if new_status not in allowed or (previous_status is not None and previous_status not in allowed):
            raise ValueError("unsupported promotion state")
        if source_kind not in {"live_ui", "owner_confirmed", "operator_confirmed", "system"}:
            raise ValueError("unsupported state-change source")
        self.client.insert("odibet_promotion_state_changes", {
            "owner_id": self._owner(owner_id), "event_id": event_id,
            "previous_status": previous_status, "new_status": new_status,
            "source_kind": source_kind, "observed_at": observed_at.isoformat(),
            "evidence_summary": evidence_summary[:240],
        })

    def update_worker_status(self, owner_id: str, status: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "worker_state", "auth_state", "browser_state", "worker_process_alive",
            "worker_id", "last_heartbeat", "last_observed_at",
            "last_successful_observation_at", "worker_started_at", "reconnect_count",
            "last_error_code",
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
        if status.get("browser_state", "unknown") not in {
            "unknown", "starting", "connected", "disconnected", "blocked"
        }:
            raise ValueError("unsupported browser_state")
        if "worker_process_alive" in status and not isinstance(status["worker_process_alive"], bool):
            raise ValueError("worker_process_alive must be boolean")
        row = {"owner_id": self._owner(owner_id), **status}
        if row.get("worker_id"):
            row["worker_id"] = str(UUID(str(row["worker_id"])))
        if "reconnect_count" in row and (not isinstance(row["reconnect_count"], int) or row["reconnect_count"] < 0):
            raise ValueError("reconnect_count must be a non-negative integer")
        for field in ("last_heartbeat", "last_observed_at", "last_successful_observation_at", "worker_started_at"):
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
