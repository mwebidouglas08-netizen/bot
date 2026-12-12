from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import timezone
from typing import Optional

from .types import (
    Confidence,
    ObservationSource,
    PromotionEvent,
    PromotionStatus,
    PromotionType,
    VisibleEvidence,
)

_FREE_BET = re.compile(r"\bfree[\s-]?bets?\b", re.IGNORECASE)
_FREE_BET_ANNOUNCEMENT = re.compile(
    r"(?:\b(?:you(?:['’]ve)?\s+got|you\s+have\s+got|received|awarded|new)\s+(?:a\s+)?free[\s-]?bets?\b"
    r"|\bfree[\s-]?bets?\s+(?:is|are|has|have)\s+(?:been\s+)?(?:awarded|received|available|released)\b"
    r"|\bfree[\s-]?bets?\s+(?:available|awarded|received|released)\b"
    r"|\bclaim\s+(?:your\s+)?free[\s-]?bets?\b)",
    re.IGNORECASE,
)
_TICKET_RAIN = re.compile(r"\bticket[\s-]?rain\b", re.IGNORECASE)
_RAIN_ANNOUNCEMENT = re.compile(
    r"\brain\s+(?:has\s+been\s+)?(?:dropped|started|is\s+available|available)\b",
    re.IGNORECASE,
)
_STATUS_WORDS = {
    "available": PromotionStatus.AVAILABLE,
    "claim": PromotionStatus.AVAILABLE,
    "claimable": PromotionStatus.AVAILABLE,
    "claimdisabled": PromotionStatus.UNKNOWN,
    "claim disabled": PromotionStatus.UNKNOWN,
    "claimed": PromotionStatus.CLAIMED,
    "already claimed": PromotionStatus.CLAIMED,
    "distributed": PromotionStatus.CLAIMED,
    "expired": PromotionStatus.EXPIRED,
    "unavailable": PromotionStatus.UNAVAILABLE,
    "not available": PromotionStatus.UNAVAILABLE,
}
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_HANDLE = re.compile(r"(?<!\w)@[A-Za-z0-9_.-]{2,}")


def _utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "")
    value = _EMAIL.sub("[redacted-email]", value)
    value = _HANDLE.sub("[redacted-handle]", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value[:520]


def _redacted_display(value: str, promotion_type: PromotionType) -> str:
    text = _normalize_text(value)
    terms = {
        PromotionType.RAIN: re.compile(r"\brain\b", re.IGNORECASE),
        PromotionType.FREE_BET: _FREE_BET,
        PromotionType.UNKNOWN: re.compile(r"$^"),
    }
    match = terms[promotion_type].search(text)
    if not match:
        return ""
    # Drop a possible sender prefix and common author suffixes before persistence.
    display = text[match.start():]
    display = re.sub(r"\s+(?:sent\s+)?(?:by|from)\s+[^,;.!|]{1,80}", "", display, flags=re.IGNORECASE)
    return display.strip()[:280]


def _classify(evidence: VisibleEvidence) -> tuple[PromotionType, bool]:
    message_type = re.sub(r"[^a-z]", "", (evidence.message_type or "").lower())
    if message_type in {"rain", "ticketrain"}:
        return PromotionType.RAIN, True
    if message_type in {"freebet", "freebets"}:
        return PromotionType.FREE_BET, True

    has_rain_token = bool(re.search(r"\brain\b", evidence.visible_text, re.IGNORECASE) or _TICKET_RAIN.search(evidence.visible_text))
    has_rain_announcement = bool(_TICKET_RAIN.search(evidence.visible_text) or _RAIN_ANNOUNCEMENT.search(evidence.visible_text))
    has_free_bet = bool(_FREE_BET_ANNOUNCEMENT.search(evidence.visible_text))
    if has_rain_token and has_free_bet:
        return PromotionType.UNKNOWN, False
    if has_rain_announcement:
        return PromotionType.RAIN, False
    if has_free_bet:
        return PromotionType.FREE_BET, False
    return PromotionType.UNKNOWN, False


def _status(evidence: VisibleEvidence) -> PromotionStatus:
    status = re.sub(r"\s+", " ", re.sub(r"[^a-z ]", "", (evidence.visible_status or "").lower())).strip()
    if status in _STATUS_WORDS:
        return _STATUS_WORDS[status]
    text = evidence.visible_text.lower()
    if "already claimed" in text or re.search(r"\b(claimed|distributed)\b", text):
        return PromotionStatus.CLAIMED
    if re.search(r"\b(expired|expiry)\b", text):
        return PromotionStatus.EXPIRED
    if re.search(r"\b(unavailable|not available)\b", text):
        return PromotionStatus.UNAVAILABLE
    if re.search(r"\bavailable\b", text):
        return PromotionStatus.AVAILABLE
    if evidence.claim_control_visible and not evidence.claim_control_disabled:
        return PromotionStatus.AVAILABLE
    if evidence.claim_control_disabled:
        # A disabled button can mean several things; do not guess.
        return PromotionStatus.UNKNOWN
    return PromotionStatus.ANNOUNCED


def _confidence(evidence: VisibleEvidence, structured: bool, message_type_known: bool) -> Confidence:
    has_stable_identity = bool(evidence.visible_promotion_id or evidence.visible_message_id)
    if structured and has_stable_identity:
        return Confidence.HIGH
    if structured or (message_type_known and has_stable_identity):
        return Confidence.MEDIUM
    if evidence.visible_timestamp:
        return Confidence.MEDIUM
    return Confidence.LOW


def _safe_amount(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    candidate = value.strip()
    if len(candidate) > 80 or not re.fullmatch(r"[0-9][0-9.,\s]*(?:[A-Za-z]{3}|[$€£])?", candidate):
        return None
    return candidate


def _event_id(evidence: VisibleEvidence, promotion_type: PromotionType, display_text: str) -> tuple[str, str]:
    stable_id = evidence.visible_promotion_id or evidence.visible_message_id
    if stable_id:
        identity = f"external:{promotion_type.value}:{stable_id.strip()}"
        quality = "visible_id"
    else:
        timestamp = _utc(evidence.visible_timestamp)
        timestamp_text = timestamp.isoformat(timespec="microseconds") if timestamp else "timestamp-missing"
        identity = f"fingerprint:{promotion_type.value}:{timestamp_text}:{display_text.casefold()}"
        quality = "fingerprint_only"
    return hashlib.sha256(("odibet:" + identity).encode("utf-8")).hexdigest(), quality


def detect_promotion(evidence: VisibleEvidence) -> Optional[PromotionEvent]:
    """Create a candidate only when visible evidence supports a promotion type.

    `source` is carried through unchanged. Static bundle strings, fixtures,
    simulation, and historical imports can never be elevated to live UI evidence.
    """
    promotion_type, structured = _classify(evidence)
    if promotion_type is PromotionType.UNKNOWN:
        return None
    display_text = _redacted_display(evidence.visible_text, promotion_type)
    if not display_text:
        return None
    message_type_known = bool(evidence.message_type)
    confidence = _confidence(evidence, structured, message_type_known)
    event_id, identity_quality = _event_id(evidence, promotion_type, display_text)
    return PromotionEvent(
        event_id=event_id,
        source=evidence.source,
        promotion_type=promotion_type,
        status=_status(evidence),
        confidence=confidence,
        observed_at=_utc(evidence.observed_at),
        visible_timestamp=_utc(evidence.visible_timestamp),
        visible_message_id=evidence.visible_message_id,
        visible_promotion_id=evidence.visible_promotion_id,
        display_text=display_text,
        expiry_at=_utc(evidence.expiry_at),
        amount_display=_safe_amount(evidence.amount_display),
        identity_quality=identity_quality,
    )
