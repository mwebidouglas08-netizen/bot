from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Optional


class ObservationSource(str, Enum):
    LIVE_UI = "live_ui"
    STATIC_BUNDLE = "static_bundle"
    HISTORICAL_IMPORT = "historical_import"
    SIMULATED = "simulated"
    FIXTURE = "fixture"


class PromotionType(str, Enum):
    RAIN = "rain"
    FREE_BET = "free_bet"
    UNKNOWN = "unknown"


class PromotionStatus(str, Enum):
    ANNOUNCED = "announced"
    AVAILABLE = "available"
    CLAIMED = "claimed"
    EXPIRED = "expired"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class Confidence(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True)
class VisibleEvidence:
    """Small, already-redacted evidence extracted from the normal visible UI.

    This is an input contract for future browser discovery, not a DOM selector or
    an assertion that OdiBet uses these fields. Do not put sender names, cookies,
    tokens, full HTML, screenshots, or wallet cash balances in this object.
    """

    source: ObservationSource
    observed_at: datetime
    visible_text: str
    message_type: Optional[str] = None
    visible_message_id: Optional[str] = None
    visible_promotion_id: Optional[str] = None
    visible_status: Optional[str] = None
    visible_timestamp: Optional[datetime] = None
    claim_control_visible: bool = False
    claim_control_disabled: bool = False
    expiry_at: Optional[datetime] = None
    amount_display: Optional[str] = None


@dataclass(frozen=True)
class PromotionEvent:
    event_id: str
    source: ObservationSource
    promotion_type: PromotionType
    status: PromotionStatus
    confidence: Confidence
    observed_at: datetime
    visible_timestamp: Optional[datetime]
    visible_message_id: Optional[str]
    visible_promotion_id: Optional[str]
    display_text: str
    expiry_at: Optional[datetime]
    amount_display: Optional[str]
    identity_quality: str

    @property
    def is_live_observation(self) -> bool:
        return self.source == ObservationSource.LIVE_UI

    @property
    def may_notify(self) -> bool:
        """Only clear, new live announcements can enter the in-app outbox."""
        return (
            self.is_live_observation
            and self.promotion_type is not PromotionType.UNKNOWN
            and self.confidence in {Confidence.HIGH, Confidence.MEDIUM}
            and self.status in {PromotionStatus.ANNOUNCED, PromotionStatus.AVAILABLE}
        )


@dataclass(frozen=True)
class AccountCreditEvidence:
    """Evidence read from the account's visible Free Bets/Rewards area only."""

    source: ObservationSource
    entry_id: Optional[str]
    value_type: str
    amount: Optional[Decimal]
    currency: Optional[str]
    state: str
    observed_at: datetime
    expires_at: Optional[datetime] = None


@dataclass(frozen=True)
class CreditVerification:
    status: str
    confirmed: bool
    entry_id: Optional[str]
    value_type: str
    amount: Optional[Decimal]
    currency: Optional[str]
    observed_at: datetime
    expires_at: Optional[datetime]
    reason: str
