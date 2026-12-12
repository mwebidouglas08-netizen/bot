"""Separate persistent worker entrypoint; never run inside FastAPI/Vercel."""
from __future__ import annotations

import asyncio
import logging
import os
import signal
import sys

from .browser_observer import PlaywrightVisibleObserver
from .notifications import TelegramNotificationTransport
from .supabase_store import SupabaseOdiBetStore
from .worker import OdiBetWorker, PermissionGateClosed, WorkerSettings


logging.basicConfig(
    level=os.getenv("ODIBET_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
LOGGER = logging.getLogger("odibet.worker")


def _telegram_transport() -> TelegramNotificationTransport | None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token and not chat_id:
        return None
    if not token or not chat_id:
        raise ValueError("both Telegram notification settings are required when either is set")
    return TelegramNotificationTransport(token, chat_id)


async def serve() -> int:
    try:
        settings = WorkerSettings.from_env()
        store = SupabaseOdiBetStore()
        observer = PlaywrightVisibleObserver(
            aviator_url=settings.aviator_url,
            allowed_hosts=set(settings.allowed_hosts),
            profile_dir=str(settings.profile_dir),
            headless=True,
            interval_seconds=settings.poll_seconds,
        )
        worker = OdiBetWorker(
            settings=settings, observer=observer, store=store,
            telegram=_telegram_transport(),
        )
    except PermissionGateClosed as exc:
        LOGGER.error("worker_not_started code=%s", str(exc))
        return 2
    except Exception as exc:
        # Deliberately log only a safe class/code, never repr/str or env values.
        LOGGER.error("worker_configuration_failed error_type=%s", type(exc).__name__)
        return 2

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, signal_name, None)
        if sig is not None:
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except (NotImplementedError, RuntimeError):
                pass
    LOGGER.info("worker_starting worker_id=%s", settings.worker_id)
    try:
        await worker.run(stop_event)
    except Exception as exc:
        # Keep transport, database, and browser details out of process logs.
        LOGGER.error("worker_exited_unexpectedly error_type=%s", type(exc).__name__)
        return 1
    LOGGER.info("worker_stopped worker_id=%s", settings.worker_id)
    return 0


def main() -> int:
    try:
        return asyncio.run(serve())
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
