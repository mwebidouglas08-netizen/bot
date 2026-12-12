"""Read-only OdiBet monitoring primitives; no browser or claim automation starts here."""

from .detector import detect_promotion
from .types import (
    Confidence,
    ObservationSource,
    PromotionStatus,
    PromotionType,
    VisibleEvidence,
)

__all__ = [
    "Confidence",
    "ObservationSource",
    "PromotionStatus",
    "PromotionType",
    "VisibleEvidence",
    "detect_promotion",
]
