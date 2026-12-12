import asyncio
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

import pytest

from app.services.odibet_monitoring.browser_observer import (
    BrowserSessionDisconnected,
    ManualInterventionRequired,
)
from app.services.odibet_monitoring.notifications import (
    DashboardNotification,
    NotificationDeliveryError,
    TelegramNotificationTransport,
    deliver_telegram_batch,
)
from app.services.odibet_monitoring.types import ObservationSource, VisibleEvidence
from app.services.odibet_monitoring.worker import (
    OdiBetWorker,
    PermissionGateClosed,
    WorkerSettings,
)

OWNER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
WORKER = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def run_async(test_fn):
    @wraps(test_fn)
    def wrapper(*args, **kwargs):
        return asyncio.run(test_fn(*args, **kwargs))
    return wrapper


def settings(**overrides):
    values = dict(
        owner_id=OWNER,
        worker_id=WORKER,
        observation_authorized=True,
        cloud_session_authorized=True,
        monitor_enabled=True,
        aviator_url="https://odibet.example/aviator",
        allowed_hosts=frozenset({"odibet.example"}),
        profile_dir=Path("/var/lib/odibet/profile"),
        poll_seconds=0.5,
        lease_seconds=90,
        max_reconnects=2,
    )
    values.update(overrides)
    return WorkerSettings(**values)


def evidence():
    return VisibleEvidence(
        source=ObservationSource.LIVE_UI,
        observed_at=NOW,
        visible_text="Rain dropped now",
        visible_timestamp=NOW,
    )


class FakeObserver:
    def __init__(self, items=None, start_error=None, observe_error=None):
        self.items = items or []
        self.start_error = start_error
        self.observe_error = observe_error
        self.started = 0
        self.closed = 0
        self.observed = 0

    async def start(self):
        self.started += 1
        if self.start_error:
            raise self.start_error

    async def observe_once(self):
        self.observed += 1
        if self.observe_error:
            raise self.observe_error
        return self.items

    async def close(self):
        self.closed += 1


class FakeStore:
    def __init__(self, stop_event=None, lease=True):
        self.stop_event = stop_event
        self.lease = lease
        self.statuses = []
        self.events = []
        self.notifications = []
        self.audits = []
        self.errors = []
        self.releases = 0

    def get_monitor_configuration(self, owner_id):
        return {"monitor_enabled": True, "observation_authorized": True,
                "cloud_session_authorized": True,
                "notification_channels": ["dashboard", "telegram"]}

    def update_worker_status(self, owner_id, value):
        self.statuses.append(value)
        return value

    def try_acquire_worker_lease(self, owner_id, worker_id, lease_seconds):
        return self.lease

    def release_worker_lease(self, owner_id, worker_id):
        self.releases += 1
        return True

    def record_audit_event(self, owner_id, event_code, **kwargs):
        self.audits.append((event_code, kwargs))

    def record_monitoring_error(self, *args):
        self.errors.append(args)

    def record_live_promotion(self, owner_id, event):
        self.events.append(event)
        return len(self.events) == 1

    def enqueue_dashboard_notification(self, owner_id, event):
        self.notifications.append(("dashboard", event.event_id))
        if self.stop_event:
            self.stop_event.set()
        return True

    def enqueue_notification(self, owner_id, event, channel):
        self.notifications.append((channel, event.event_id))
        return True


@run_async
async def test_worker_persists_and_queues_only_new_live_detection_then_stops_cleanly():
    stop = asyncio.Event()
    observer = FakeObserver([evidence()])
    store = FakeStore(stop_event=stop)
    worker = OdiBetWorker(settings=settings(), observer=observer, store=store)
    await worker.run(stop)
    assert observer.started == 1 and observer.observed == 1 and observer.closed == 1
    assert len(store.events) == 1
    assert store.notifications[0][0] == "dashboard"
    assert store.releases == 1
    assert store.statuses[-1]["worker_state"] == "stopped"
    assert any(code == "promotion_detected" for code, _ in store.audits)


@run_async
async def test_worker_exhausts_browser_reconnects_and_preserves_degraded_state():
    observer = FakeObserver(observe_error=BrowserSessionDisconnected("page_closed"))
    store = FakeStore()
    worker = OdiBetWorker(
        settings=settings(max_reconnects=1), observer=observer, store=store,
    )
    await worker.run(asyncio.Event())
    assert observer.started == 2
    assert observer.closed >= 2
    assert store.statuses[-1]["worker_state"] == "degraded"
    assert store.statuses[-1]["last_error_code"] == "browser_reconnect_limit"
    assert store.statuses[-1]["worker_process_alive"] is False
    assert store.statuses[-1]["browser_state"] == "disconnected"
    assert store.releases == 1


@run_async
async def test_worker_does_not_observe_after_lease_is_lost():
    class LostLeaseStore(FakeStore):
        def __init__(self):
            super().__init__()
            self.lease_calls = 0

        def try_acquire_worker_lease(self, owner_id, worker_id, lease_seconds):
            self.lease_calls += 1
            return self.lease_calls == 1

    observer = FakeObserver([evidence()])
    store = LostLeaseStore()
    worker = OdiBetWorker(settings=settings(), observer=observer, store=store)
    await worker.run(asyncio.Event())
    assert store.lease_calls == 2
    assert observer.started == 0
    assert store.statuses[-1]["worker_state"] == "degraded"
    assert store.statuses[-1]["last_error_code"] == "worker_lease_lost"
    assert store.statuses[-1]["worker_process_alive"] is False
    assert store.releases == 1


@run_async
async def test_worker_database_permission_gate_fails_closed_before_browser_start():
    class ClosedStore(FakeStore):
        def get_monitor_configuration(self, owner_id):
            return {"monitor_enabled": True, "observation_authorized": True,
                    "cloud_session_authorized": False, "notification_channels": ["dashboard"]}

    observer = FakeObserver([evidence()])
    store = ClosedStore()
    worker = OdiBetWorker(settings=settings(), observer=observer, store=store)
    await worker.run(asyncio.Event())
    assert observer.started == 0
    assert store.statuses[-1]["worker_state"] == "stopped"
    assert store.statuses[-1]["last_error_code"] == "database_permission_gate_closed"
    assert store.releases == 0


@run_async
async def test_worker_refuses_busy_lease_before_starting_browser():
    observer = FakeObserver([evidence()])
    store = FakeStore(lease=False)
    worker = OdiBetWorker(settings=settings(), observer=observer, store=store)
    await worker.run(asyncio.Event())
    assert observer.started == 0
    assert store.statuses[-1]["worker_state"] == "degraded"
    assert store.statuses[-1]["last_error_code"] == "worker_lease_busy"
    assert store.releases == 0


@run_async
async def test_worker_pauses_for_manual_reauthentication_without_retrying_challenge():
    observer = FakeObserver(start_error=ManualInterventionRequired("access_challenge"))
    store = FakeStore()
    worker = OdiBetWorker(settings=settings(), observer=observer, store=store)
    await worker.run(asyncio.Event())
    assert store.statuses[-1]["worker_state"] == "reauth_required"
    assert store.statuses[-1]["auth_state"] == "blocked"
    assert store.statuses[-1]["last_error_code"] == "access_challenge"
    assert len(store.errors) == 1
    assert observer.started == 1 and observer.closed == 1


def test_worker_constructor_fails_closed_without_permission_gates():
    with pytest.raises(PermissionGateClosed):
        OdiBetWorker(
            settings=settings(cloud_session_authorized=False),
            observer=FakeObserver(), store=FakeStore(),
        )


def test_worker_environment_requires_explicit_flags_and_exact_https_host():
    base = {
        "ODIBET_MONITOR_ENABLED": "true",
        "ODIBET_OBSERVATION_AUTHORIZED": "true",
        "ODIBET_CLOUD_SESSION_AUTHORIZED": "true",
        "ODIBET_OWNER_ID": OWNER,
        "ODIBET_AVIATOR_URL": "https://odibet.example/aviator",
        "ODIBET_ALLOWED_HOSTS": "odibet.example",
       "ODIBET_PROFILE_DIR": str(Path.cwd() / "odibet-test-profile"),
    }
    settings_value = WorkerSettings.from_env(base)
    assert settings_value.owner_id == OWNER
    assert settings_value.allowed_hosts == frozenset({"odibet.example"})
    with pytest.raises(PermissionGateClosed):
        WorkerSettings.from_env({**base, "ODIBET_CLOUD_SESSION_AUTHORIZED": "false"})
    with pytest.raises(ValueError):
        WorkerSettings.from_env({**base, "ODIBET_AVIATOR_URL": "https://evil.example/path"})
    with pytest.raises(ValueError):
        WorkerSettings.from_env({**base, "ODIBET_PROFILE_DIR": "relative/profile"})


class FakeTelegramTransport:
    def __init__(self, failures=()):
        self.failures = set(failures)
        self.sent = []

    async def send(self, notification):
        self.sent.append(notification)
        if len(self.sent) in self.failures:
            raise NotificationDeliveryError("telegram_timeout")


class FakeOutboxStore:
    def __init__(self):
        self.finished = []

    def claim_telegram_notifications(self, worker_id, limit):
        return [
            {"id": "cccccccc-cccc-4ccc-8ccc-cccccccccccc", "owner_id": OWNER,
             "event_id": "event-1", "title": "Rain detected", "body": "announcement only", "attempt_count": 1},
            {"id": "dddddddd-dddd-4ddd-8ddd-dddddddddddd", "owner_id": OWNER,
             "event_id": "event-2", "title": "Free Bet detected", "body": "not account credit", "attempt_count": 3},
        ]

    def finish_telegram_notification(self, notification_id, worker_id, **kwargs):
        self.finished.append((notification_id, kwargs))
        return True


@run_async
async def test_telegram_outbox_marks_success_and_retries_failures_with_backoff():
    store = FakeOutboxStore()
    transport = FakeTelegramTransport(failures={2})
    result = await deliver_telegram_batch(store, WORKER, transport)
    assert result == {"delivered": 1, "retrying_or_failed": 1}
    assert store.finished[0][1] == {"delivered": True}
    assert store.finished[1][1]["delivered"] is False
    assert store.finished[1][1]["error_code"] == "telegram_timeout"
    assert store.finished[1][1]["retry_seconds"] == 60


def test_telegram_sender_validates_settings_without_network():
    sender = TelegramNotificationTransport("123456:abcdefghijklmnopqrstuvwx_1234567890", "123456789")
    assert sender.timeout_seconds == 10
    with pytest.raises(ValueError):
        TelegramNotificationTransport("", "123456789")
    with pytest.raises(ValueError):
        TelegramNotificationTransport("123456:abcdefghijklmnopqrstuvwx_1234567890", "bad chat id")
