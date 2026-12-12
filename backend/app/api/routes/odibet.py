from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...config import get_settings
from ...database import get_db
from ...security.auth import get_authenticated_user_context
from ...services.odibet_monitoring import ObservationSource, VisibleEvidence, detect_promotion
from ...services.odibet_monitoring.supabase_store import SupabaseOdiBetStore
from ...services.supabase_client import SupabaseNotConfigured, SupabaseService, SupabaseUserClient

router = APIRouter()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


class ObservationIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    observedAt: Optional[str] = None
    visibleTimestamp: Optional[str] = None
    selector: Optional[str] = None
    messageType: Optional[str] = None
    visibleMessageId: Optional[str] = None
    visiblePromotionId: Optional[str] = None
    visibleStatus: Optional[str] = None
    claimControlVisible: bool = False
    claimControlDisabled: bool = False
    amountDisplay: Optional[str] = Field(default=None, max_length=80)
    controls: List[Dict[str, Any]] = Field(default_factory=list)
    dataAttrs: Dict[str, Any] = Field(default_factory=dict)
    source: str = Field(default="live_ui", max_length=32)
    pageUrl: Optional[str] = None
    external_id: Optional[str] = None


class WorkerHeartbeatIn(BaseModel):
    worker_state: str = Field(default="observing", max_length=32)
    auth_state: str = Field(default="unknown", max_length=32)
    worker_id: Optional[str] = Field(default=None, max_length=64)
    last_error_code: Optional[str] = Field(default=None, max_length=80)
    last_observed_at: Optional[str] = None


def _require_worker_token(x_odibet_worker_token: Optional[str]) -> None:
    settings = get_settings()
    expected = (settings.odibet_worker_token or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="ODIBET_WORKER_TOKEN is not configured")
    if not x_odibet_worker_token or x_odibet_worker_token.strip() != expected:
        raise HTTPException(status_code=401, detail="Invalid worker token")


def _owner_id() -> str:
    settings = get_settings()
    owner = (settings.odibet_owner_user_id or "").strip()
    if not owner:
        raise HTTPException(status_code=503, detail="ODIBET_OWNER_USER_ID is not configured")
    try:
        return str(UUID(owner))
    except Exception:
        raise HTTPException(status_code=503, detail="ODIBET_OWNER_USER_ID must be a UUID")


def _store() -> SupabaseOdiBetStore:
    try:
        return SupabaseOdiBetStore(SupabaseService())
    except SupabaseNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))


def _user_client(user: dict) -> SupabaseUserClient:
    token = user.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Missing authenticated user token")
    try:
        return SupabaseUserClient(token)
    except SupabaseNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/odibet/status")
def odibet_status(_db: Session = Depends(get_db), user: dict = Depends(get_authenticated_user_context)):
    owner = user.get("user_id") or user.get("sub")
    if not owner:
        return {
            "configured": False,
            "status": "not_connected",
            "message": "Supabase-authenticated user required for OdiBet monitoring data.",
            "worker": None,
            "promotions": [],
            "notifications": [],
            "credit_verifications": [],
            "claim_automation_enabled": False,
            "real_money_betting_enabled": False,
        }
    client = _user_client(user)
    try:
        worker_rows = client.select("odibet_worker_status", {"owner_id": f"eq.{owner}"}, columns="*")
        promotions = client.select("odibet_promotion_events", {"owner_id": f"eq.{owner}", "order": "observed_at.desc", "limit": "20"}, columns="*")
        notifications = client.select("odibet_notifications", {"owner_id": f"eq.{owner}", "order": "created_at.desc", "limit": "20"}, columns="*")
        credits = client.select("odibet_credit_verifications", {"owner_id": f"eq.{owner}", "order": "observed_at.desc", "limit": "20"}, columns="*")
    except Exception as exc:
        return {
            "configured": False,
            "status": "not_configured",
            "message": f"OdiBet monitoring tables unavailable: {type(exc).__name__}. Apply migration 20261211131500_odibet_readonly_monitoring.sql.",
            "worker": None,
            "promotions": [],
            "notifications": [],
            "credit_verifications": [],
            "claim_automation_enabled": False,
            "real_money_betting_enabled": False,
        }
    worker = worker_rows[0] if worker_rows else None
    return {
        "configured": True,
        "status": (worker or {}).get("worker_state", "not_configured"),
        "message": None,
        "worker": worker,
        "promotions": promotions,
        "notifications": notifications,
        "credit_verifications": credits,
        "claim_automation_enabled": False,
        "real_money_betting_enabled": False,
    }


@router.post("/odibet/observations")
def ingest_observation(payload: ObservationIn, x_odibet_worker_token: Optional[str] = Header(default=None)):
    _require_worker_token(x_odibet_worker_token)
    owner = _owner_id()
    source_map = {
        "live_ui": ObservationSource.LIVE_UI,
        "static_bundle": ObservationSource.STATIC_BUNDLE,
        "historical_import": ObservationSource.HISTORICAL_IMPORT,
        "simulated": ObservationSource.SIMULATED,
        "fixture": ObservationSource.FIXTURE,
    }
    source = source_map.get((payload.source or "live_ui").lower())
    if source is None:
        raise HTTPException(status_code=422, detail="Unsupported source")
    observed_at = _parse_dt(payload.observedAt) or _utc_now()
    evidence = VisibleEvidence(
        source=source,
        observed_at=observed_at,
        visible_text=payload.text,
        message_type=payload.messageType,
        visible_message_id=payload.visibleMessageId or payload.external_id,
        visible_promotion_id=payload.visiblePromotionId,
        visible_status=payload.visibleStatus,
        visible_timestamp=_parse_dt(payload.visibleTimestamp),
        claim_control_visible=payload.claimControlVisible,
        claim_control_disabled=payload.claimControlDisabled,
        amount_display=payload.amountDisplay,
    )
    event = detect_promotion(evidence)
    if event is None:
        return {"stored": False, "reason": "not_promotion_candidate"}
    store = _store()
    stored = store.record_live_promotion(owner, event)
    notified = store.enqueue_dashboard_notification(owner, event) if stored else False

    telegram: Dict[str, Any] = {"status": "skipped"}
    settings = get_settings()
    if stored and event.may_notify and settings.telegram_bot_token and settings.telegram_chat_id:
        try:
            import httpx

            msg = (
                f"OdiBet Aviator {'Rain' if event.promotion_type.value == 'rain' else 'Free Bet'} detected\n"
                f"Status: {event.status.value}\nTime: {event.observed_at.isoformat()}\n"
                f"Event: {event.event_id[:16]}\nMessage: {event.display_text[:280]}\n"
                "Verification: detection only; not proof of credited Free Bet/cash."
            )
            r = httpx.post(
                f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                json={"chat_id": settings.telegram_chat_id, "text": msg, "disable_web_page_preview": True},
                timeout=10.0,
            )
            body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            telegram = {"status": "sent" if r.status_code < 400 and body.get("ok") else "failed", "http_status": r.status_code}
        except Exception as exc:
            telegram = {"status": "failed", "error": type(exc).__name__}

    return {
        "stored": stored,
        "duplicate": not stored,
        "notification_queued": notified,
        "telegram": telegram,
        "event": {
            "event_id": event.event_id,
            "promotion_type": event.promotion_type.value,
            "status": event.status.value,
            "confidence": event.confidence.value,
            "identity_quality": event.identity_quality,
            "observed_at": event.observed_at.isoformat(),
        },
    }


@router.post("/odibet/worker/heartbeat")
def worker_heartbeat(payload: WorkerHeartbeatIn, x_odibet_worker_token: Optional[str] = Header(default=None)):
    _require_worker_token(x_odibet_worker_token)
    owner = _owner_id()
    store = _store()
    status: Dict[str, Any] = {
        "worker_state": payload.worker_state,
        "auth_state": payload.auth_state,
        "last_heartbeat": _utc_now().isoformat(),
    }
    if payload.worker_id:
        status["worker_id"] = payload.worker_id
    if payload.last_observed_at:
        parsed = _parse_dt(payload.last_observed_at)
        if parsed:
            status["last_observed_at"] = parsed.isoformat()
    if payload.last_error_code:
        status["last_error_code"] = payload.last_error_code
    row = store.update_worker_status(owner, status)
    return {"ok": True, "status": row}

