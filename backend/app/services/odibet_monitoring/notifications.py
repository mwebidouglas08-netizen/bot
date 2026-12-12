from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import Protocol
from uuid import UUID

from .types import PromotionEvent


class DeliveryStatus(str, Enum):
    QUEUED = "queued"
    DELIVERED = "delivered"
    FAILED = "failed"


@dataclass(frozen=True)
class DashboardNotification:
    owner_id: str
    event_id: str
    channel: str
    title: str
    body: str
    status: DeliveryStatus = DeliveryStatus.QUEUED


class NotificationOutbox(Protocol):
    def enqueue_once(self, notification: DashboardNotification) -> bool:
        """Return True only when this owner/event/channel was newly queued."""


class InMemoryNotificationOutbox:
    """Test-only dedupe store. Production persistence uses SupabaseOdiBetStore."""

    def __init__(self) -> None:
        self._keys: set[tuple[str, str, str]] = set()
        self._lock = Lock()

    def enqueue_once(self, notification: DashboardNotification) -> bool:
        key = (notification.owner_id, notification.event_id, notification.channel)
        with self._lock:
            if key in self._keys:
                return False
            self._keys.add(key)
            return True


class NotificationService:
    """Prepare dashboard notifications; no external transport is configured."""

    def __init__(self, outbox: NotificationOutbox) -> None:
        self.outbox = outbox

    def queue_promotion(self, owner_id: str, event: PromotionEvent) -> bool:
        if not event.may_notify:
            return False
        owner_id = str(UUID(owner_id))
        title = "Rain promotion detected" if event.promotion_type.value == "rain" else "Free Bet promotion detected"
        body = (
            f"Type: {event.promotion_type.value}; detected: {event.observed_at.isoformat()}; "
            f"visible status: {event.status.value}. "
            f"This is an announcement, not a claim or credit confirmation."
        )
        return self.outbox.enqueue_once(DashboardNotification(
            owner_id=owner_id,
            event_id=event.event_id,
            channel="dashboard",
            title=title,
            body=body,
        ))
