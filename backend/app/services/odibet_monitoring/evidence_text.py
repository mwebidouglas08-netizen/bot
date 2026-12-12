"""Conservative text evidence normalization shared by local and cloud observers."""
from __future__ import annotations

import re

PROMO_RE = re.compile(r"\b(rain|free[\s-]?bets?|claim(?:ed)?|expired|distributed)\b", re.I)
FREE_BET_RE = re.compile(r"\bfree[\s-]?bets?\b", re.I)
RAIN_RE = re.compile(r"\brain\b", re.I)
CLAIM_RE = re.compile(r"\b(claim|claimed|already claimed|expired|distributed)\b", re.I)
RAIN_ANNOUNCEMENT_RE = re.compile(
    r"\b(?:ticket[\s-]?rain\b|rain\s+(?:has\s+been\s+)?(?:dropped|started|is\s+available|available))",
    re.I,
)
FREE_BET_ANNOUNCEMENT_RE = re.compile(
    r"(?:\b(?:you(?:['’]ve)?\s+got|you\s+have\s+got|received|awarded|new)\s+(?:a\s+)?free[\s-]?bets?\b"
    r"|\bfree[\s-]?bets?\s+(?:is|are|has|have)\s+(?:been\s+)?(?:awarded|received|available|released)\b"
    r"|\bfree[\s-]?bets?\s+(?:available|awarded|received|released)\b"
    r"|\bclaim\s+(?:your\s+)?free[\s-]?bets?\b)",
    re.I,
)


def sanitize_promo_text(text: str) -> str:
    """Retain promotion-focused suffixes while reducing sender leakage."""
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[redacted-email]", text)
    text = re.sub(r"(?<!\w)@[A-Za-z0-9_.-]{2,}", "[redacted-handle]", text)
    lines = []
    for line in re.split(r"[\r\n]+", text):
        line = re.sub(r"\s+", " ", line).strip()
        match = PROMO_RE.search(line)
        if not match:
            continue
        # Drop prefixes such as a visible sender name before "Rain"/"Free Bet".
        line = line[match.start():]
        lines.append(line[:280])
    return " | ".join(lines)[:520]


def classify(text: str) -> str:
    has_rain = bool(RAIN_ANNOUNCEMENT_RE.search(text))
    has_free_bet = bool(FREE_BET_ANNOUNCEMENT_RE.search(text))
    if has_rain and has_free_bet:
        return "ambiguous_rain_and_free_bet"
    if has_rain:
        return "rain_candidate"
    if has_free_bet:
        return "free_bet_candidate"
    if CLAIM_RE.search(text):
        return "claim_or_promotion_status_candidate"
    return "ordinary_chat_or_other"


def state_hints(text: str, controls: list[dict]) -> list[str]:
    joined = text + " " + " ".join(str(c.get("label", "")) for c in controls)
    hints = []
    if re.search(r"\b(expired|expiry|expires)\b", joined, re.I):
        hints.append("expired_text_visible")
    if re.search(r"\b(already\s+claimed|claimed|distributed)\b", joined, re.I):
        hints.append("claimed_or_distributed_text_visible")
    if any(re.search(r"\bclaim\b", str(c.get("label", "")), re.I) for c in controls):
        hints.append("claim_control_visible_not_clicked")
    if any(c.get("disabled") and re.search(r"claim", str(c.get("label", "")), re.I) for c in controls):
        hints.append("claim_control_disabled")
    return hints
