from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from enum import Enum
from threading import Lock
from typing import Any, Protocol
from uuid import UUID

import httpx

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
    """Prepare dashboard notifications; external delivery uses the persistent outbox."""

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


class NotificationDeliveryError(RuntimeError):
    """Safe, non-sensitive provider error code; never contains response bodies."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code)


class TelegramNotificationTransport:
    """Telegram Bot API sender. Tokens are only read from process memory/env."""

    def __init__(self, bot_token: str, chat_id: str, *, timeout_seconds: float = 10.0) -> None:
        if not re.fullmatch(r"[0-9]{5,20}:[A-Za-z0-9_-]{20,200}", bot_token):
            raise ValueError("TELEGRAM_BOT_TOKEN has an invalid shape")
        if not re.fullmatch(r"-?[0-9]{5,25}|@[A-Za-z0-9_]{5,32}", chat_id):
            raise ValueError("TELEGRAM_CHAT_ID has an invalid shape")
        if not 1 <= timeout_seconds <= 30:
            raise ValueError("timeout_seconds must be between 1 and 30")
        self._bot_token = bot_token
        self._chat_id = chat_id
        self.timeout_seconds = timeout_seconds

    async def _post(self, url: str, payload: dict[str, Any]) -> httpx.Response:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            return await client.post(url, json=payload)

    async def send(self, notification: DashboardNotification) -> None:
        url = f"https://api.telegram.org/bot{self._bot_token}/sendMessage"
        try:
            response = await self._post(url, {
                "chat_id": self._chat_id,
                "text": f"{notification.title}\n{notification.body}",
                "disable_web_page_preview": True,
            })
        except httpx.TimeoutException as exc:
            raise NotificationDeliveryError("telegram_timeout") from exc
        except httpx.HTTPError as exc:
            raise NotificationDeliveryError("telegram_network_error") from exc
        if response.status_code < 200 or response.status_code >= 300:
            raise NotificationDeliveryError("telegram_http_error")
        try:
            result = response.json()
        except ValueError as exc:
            raise NotificationDeliveryError("telegram_invalid_response") from exc
        if not isinstance(result, dict) or result.get("ok") is not True:
            raise NotificationDeliveryError("telegram_rejected")


async def deliver_telegram_batch(store: Any, worker_id: str, transport: TelegramNotificationTransport, limit: int = 10) -> dict[str, int]:
    """Claim outbox rows atomically and persist success/retry state per row."""
    rows = await asyncio.to_thread(store.claim_telegram_notifications, worker_id, limit)
    totals = {"delivered": 0, "retrying_or_failed": 0}
    for row in rows:
        notification = DashboardNotification(
            owner_id=str(row["owner_id"]),
            event_id=str(row["event_id"]),
            channel="telegram",
            title=str(row["title"]),
            body=str(row["body"]),
        )
        try:
            await transport.send(notification)
        except NotificationDeliveryError as exc:
            attempt = max(1, int(row.get("attempt_count") or 1))
            retry_seconds = min(3600, 15 * (2 ** min(attempt - 1, 8)))
            await asyncio.to_thread(
                store.finish_telegram_notification,
                str(row["id"]), worker_id, delivered=False,
                error_code=exc.code, retry_seconds=retry_seconds,
            )
            totals["retrying_or_failed"] += 1
        else:
            await asyncio.to_thread(
                store.finish_telegram_notification,
                str(row["id"]), worker_id, delivered=True,
            )
            totals["delivered"] += 1
    return totals
