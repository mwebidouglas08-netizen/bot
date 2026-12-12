"""Long-running observation worker orchestration (disabled unless explicitly gated)."""
from __future__ import annotations

import asyncio
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from .browser_observer import BrowserSessionDisconnected, ManualInterventionRequired
from .detector import detect_promotion
from .notifications import TelegramNotificationTransport, deliver_telegram_batch
from .types import ObservationSource


class PermissionGateClosed(RuntimeError):
    pass


class Observer(Protocol):
    async def start(self) -> None: ...
    async def observe_once(self) -> list[Any]: ...
    async def close(self) -> None: ...


@dataclass(frozen=True)
class WorkerSettings:
    owner_id: str
    worker_id: str
    observation_authorized: bool
    cloud_session_authorized: bool
    monitor_enabled: bool
    aviator_url: str
    allowed_hosts: frozenset[str]
    profile_dir: Path
    poll_seconds: float = 1.5
    lease_seconds: int = 90
    max_reconnects: int = 5

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "WorkerSettings":
        env = env or os.environ
        enabled = env.get("ODIBET_MONITOR_ENABLED", "false").strip().lower() == "true"
        observation_allowed = env.get("ODIBET_OBSERVATION_AUTHORIZED", "false").strip().lower() == "true"
        cloud_allowed = env.get("ODIBET_CLOUD_SESSION_AUTHORIZED", "false").strip().lower() == "true"
        if not enabled:
            raise PermissionGateClosed("monitor_disabled")
        if not observation_allowed or not cloud_allowed:
            raise PermissionGateClosed("required_operator_permission_not_confirmed")
        if env.get("VERCEL") == "1":
            raise PermissionGateClosed("persistent_worker_not_supported_on_vercel")
        try:
            owner_id = str(uuid.UUID(env["ODIBET_OWNER_ID"]))
        except (KeyError, ValueError) as exc:
            raise ValueError("ODIBET_OWNER_ID must be the owner's Supabase UUID") from exc
        worker_id = str(uuid.UUID(env.get("ODIBET_WORKER_ID", str(uuid.uuid4()))))
        aviator_url = env.get("ODIBET_AVIATOR_URL", "").strip()
        parsed = urlsplit(aviator_url)
        host = (parsed.hostname or "").lower()
        hosts = frozenset(
            part.strip().lower().rstrip(".")
            for part in env.get("ODIBET_ALLOWED_HOSTS", "").split(",")
            if part.strip()
        )
        if parsed.scheme != "https" or not host or host not in hosts:
            raise ValueError("ODIBET_AVIATOR_URL must be HTTPS and match ODIBET_ALLOWED_HOSTS")
        if parsed.username or parsed.password or parsed.fragment:
            raise ValueError("ODIBET_AVIATOR_URL cannot include credentials or a fragment")
        profile_dir = Path(env.get("ODIBET_PROFILE_DIR", "")).expanduser()
        if not str(profile_dir) or not profile_dir.is_absolute():
            raise ValueError("ODIBET_PROFILE_DIR must be an absolute persistent-volume path")
        try:
            poll_seconds = float(env.get("ODIBET_POLL_SECONDS", "1.5"))
            lease_seconds = int(env.get("ODIBET_LEASE_SECONDS", "90"))
            max_reconnects = int(env.get("ODIBET_MAX_RECONNECTS", "5"))
        except ValueError as exc:
            raise ValueError("invalid OdiBet worker timing configuration") from exc
        if not 0.5 <= poll_seconds <= 30:
            raise ValueError("ODIBET_POLL_SECONDS must be between 0.5 and 30")
        if not 30 <= lease_seconds <= 300:
            raise ValueError("ODIBET_LEASE_SECONDS must be between 30 and 300")
        if not 1 <= max_reconnects <= 10:
            raise ValueError("ODIBET_MAX_RECONNECTS must be between 1 and 10")
        return cls(
            owner_id=owner_id,
            worker_id=worker_id,
            observation_authorized=observation_allowed,
            cloud_session_authorized=cloud_allowed,
            monitor_enabled=enabled,
            aviator_url=aviator_url,
            allowed_hosts=hosts,
            profile_dir=profile_dir,
            poll_seconds=poll_seconds,
            lease_seconds=lease_seconds,
            max_reconnects=max_reconnects,
        )


class OdiBetWorker:
    def __init__(
        self,
        *,
        settings: WorkerSettings,
        observer: Observer,
        store: Any,
        telegram: TelegramNotificationTransport | None = None,
    ) -> None:
        if not settings.monitor_enabled or not settings.observation_authorized or not settings.cloud_session_authorized:
            raise PermissionGateClosed("required_operator_permission_not_confirmed")
        self.settings = settings
        self.observer = observer
        self.store = store
        self.telegram = telegram
        self.started_at: datetime | None = None
        self.notification_channels: frozenset[str] = frozenset()

    async def _store(self, method: str, *args: Any, **kwargs: Any) -> Any:
        return await asyncio.to_thread(getattr(self.store, method), *args, **kwargs)

    async def _status(
        self, worker_state: str, auth_state: str = "unknown", error_code: str | None = None,
        last_observed_at: str | None = None,
        reconnect_count: int = 0,
        process_alive: bool = True,
        browser_state: str | None = None,
    ) -> None:
        status = {
            "worker_state": worker_state,
            "auth_state": auth_state,
            "worker_id": self.settings.worker_id,
            "worker_started_at": self.started_at.isoformat() if self.started_at else None,
            "worker_process_alive": process_alive,
            "last_error_code": error_code,
            "last_heartbeat": datetime.now(timezone.utc).isoformat(),
            "reconnect_count": reconnect_count,
        }
        if last_observed_at:
            status["last_observed_at"] = last_observed_at
            status["last_successful_observation_at"] = last_observed_at
        if browser_state is not None:
            status["browser_state"] = browser_state
        await self._store("update_worker_status", self.settings.owner_id, status)

    async def _report_error(self, code: str, category: str) -> None:
        safe_code = code.lower()
        if not re.fullmatch(r"[a-z0-9_.-]{1,80}", safe_code):
            safe_code = "worker_error"
        try:
            await self._store(
                "record_monitoring_error", self.settings.owner_id,
                self.settings.worker_id, safe_code, category,
            )
        except Exception:
            # Avoid leaking raw database/browser error details into logs.
            pass

    async def _process_evidence(self, evidence: Any) -> None:
        event = detect_promotion(evidence)
        if event is None or event.source != ObservationSource.LIVE_UI:
            return
        created = await self._store("record_live_promotion", self.settings.owner_id, event)
        if created:
            await self._store(
                "record_audit_event", self.settings.owner_id, "promotion_detected",
                event_id=event.event_id,
                details={"promotion_type": event.promotion_type.value, "status": event.status.value, "confidence": event.confidence.value},
            )
        # Retry enqueueing on later observations too: the event insert and the
        # outbox insert are separate transactions, so an interrupted cycle must
        # not permanently lose its notification. Unique owner/event/channel
        # keys keep this idempotent.
        dashboard_queued = False
        if "dashboard" in self.notification_channels:
            dashboard_queued = await self._store("enqueue_dashboard_notification", self.settings.owner_id, event)
        if dashboard_queued:
            await self._store(
                "record_audit_event", self.settings.owner_id, "notification_queued",
                event_id=event.event_id, details={"channel": "dashboard"},
            )
        if self.telegram is not None and "telegram" in self.notification_channels:
            queued = await self._store("enqueue_notification", self.settings.owner_id, event, "telegram")
            if queued:
                await self._store(
                    "record_audit_event", self.settings.owner_id, "notification_queued",
                    event_id=event.event_id, details={"channel": "telegram"},
                )

    async def _wait_or_stop(self, stop_event: asyncio.Event, seconds: float) -> bool:
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=seconds)
            return True
        except asyncio.TimeoutError:
            return False

    async def run(self, stop_event: asyncio.Event) -> None:
        configuration = await self._store("get_monitor_configuration", self.settings.owner_id)
        gates_open = bool(configuration) and all(
            configuration.get(flag) is True
            for flag in ("monitor_enabled", "observation_authorized", "cloud_session_authorized")
        )
        channels = configuration.get("notification_channels", []) if configuration else []
        if not isinstance(channels, list) or any(channel not in {"dashboard", "telegram"} for channel in channels):
            channels = []
            gates_open = False
        if not gates_open:
            await self._status("stopped", error_code="database_permission_gate_closed", process_alive=False, browser_state="unknown")
            return
        self.notification_channels = frozenset(channels)
        await self._status("starting", browser_state="starting")
        acquired = await self._store(
            "try_acquire_worker_lease", self.settings.owner_id,
            self.settings.worker_id, self.settings.lease_seconds,
        )
        if not acquired:
            await self._status("degraded", error_code="worker_lease_busy", process_alive=False, browser_state="unknown")
            return
        await self._store(
            "record_audit_event", self.settings.owner_id, "lease_acquired",
            details={},
        )
        self.started_at = datetime.now(timezone.utc)
        started = False
        auth_state = "unknown"
        reconnects = 0
        backoff_seconds = 1.0
        last_observed_at: str | None = None
        terminal_state: str | None = None
        terminal_error: str | None = None
        try:
            while not stop_event.is_set():
                try:
                    renewed = await self._store(
                        "try_acquire_worker_lease", self.settings.owner_id,
                        self.settings.worker_id, self.settings.lease_seconds,
                    )
                    if not renewed:
                        terminal_state = "degraded"
                        terminal_error = "worker_lease_lost"
                        await self._report_error(terminal_error, "configuration")
                        await self._store(
                            "record_audit_event", self.settings.owner_id, "lease_lost",
                            details={"error_code": terminal_error},
                        )
                        await self._status(terminal_state, error_code=terminal_error, last_observed_at=last_observed_at, browser_state="connected" if started else "disconnected")
                        return
                    if not started:
                        await self.observer.start()
                        started = True
                        auth_state = "valid"
                        await self._store(
                            "record_audit_event", self.settings.owner_id, "monitor_started",
                            details={},
                        )
                    observations = await self.observer.observe_once()
                    observed_at = datetime.now(timezone.utc).isoformat()
                    last_observed_at = observed_at
                    await self._status("observing", auth_state="valid", last_observed_at=observed_at, reconnect_count=reconnects, browser_state="connected")
                    for item in observations:
                        await self._process_evidence(item)
                    if self.telegram is not None:
                        await deliver_telegram_batch(self.store, self.settings.worker_id, self.telegram)
                    terminal_state = None
                    terminal_error = None
                    reconnects = 0
                    backoff_seconds = 1.0
                    if await self._wait_or_stop(stop_event, self.settings.poll_seconds):
                        break
                except ManualInterventionRequired as exc:
                    code = exc.code if exc.code in {"reauth_required", "access_challenge", "unexpected_host"} else "manual_intervention_required"
                    auth_state = "blocked" if code in {"access_challenge", "unexpected_host"} else "reauth_required"
                    terminal_state = "reauth_required"
                    terminal_error = code
                    await self._report_error(code, "authentication")
                    await self._status(terminal_state, auth_state=auth_state, error_code=terminal_error, last_observed_at=last_observed_at, browser_state="blocked" if auth_state == "blocked" else "disconnected")
                    await self._store(
                        "record_audit_event", self.settings.owner_id, "reauth_required",
                        details={"error_code": code},
                    )
                    return
                except BrowserSessionDisconnected:
                    reconnects += 1
                    terminal_state = "degraded"
                    terminal_error = "browser_disconnected"
                    await self._report_error(terminal_error, "browser")
                    await self._status(terminal_state, auth_state=auth_state, error_code=terminal_error, last_observed_at=last_observed_at, reconnect_count=reconnects, browser_state="disconnected")
                    try:
                        await self.observer.close()
                    except Exception:
                        pass
                    started = False
                    if reconnects > self.settings.max_reconnects:
                        terminal_error = "browser_reconnect_limit"
                        await self._report_error(terminal_error, "browser")
                        await self._status(terminal_state, auth_state=auth_state, error_code=terminal_error, last_observed_at=last_observed_at, reconnect_count=reconnects, browser_state="disconnected")
                        return
                    if await self._wait_or_stop(stop_event, min(60.0, backoff_seconds)):
                        break
                    backoff_seconds = min(60.0, backoff_seconds * 2)
                except Exception:
                    terminal_state = "degraded"
                    terminal_error = "worker_cycle_failed"
                    await self._report_error(terminal_error, "unknown")
                    await self._status(terminal_state, auth_state=auth_state, error_code=terminal_error, last_observed_at=last_observed_at, reconnect_count=reconnects, browser_state="connected" if started else "disconnected")
                    if await self._wait_or_stop(stop_event, min(60.0, backoff_seconds)):
                        break
                    backoff_seconds = min(60.0, backoff_seconds * 2)
        finally:
            try:
                await self.observer.close()
            except Exception:
                pass
            try:
                await self._store("release_worker_lease", self.settings.owner_id, self.settings.worker_id)
                await self._store(
                    "record_audit_event", self.settings.owner_id, "monitor_stopped", details={},
                )
                final_state = terminal_state or "stopped"
                final_browser_state = "blocked" if auth_state == "blocked" else "disconnected"
                await self._status(
                    final_state, auth_state=auth_state, error_code=terminal_error,
                    last_observed_at=last_observed_at, reconnect_count=reconnects,
                    process_alive=False, browser_state=final_browser_state,
                )
            except Exception:
                pass
