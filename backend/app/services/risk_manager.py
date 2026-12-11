
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class RiskLimits:
    max_stake: float
    max_session_exposure: float
    max_session_loss: float
    max_daily_loss: float
    max_consecutive_losses: int
    max_rounds_per_session: int
    max_session_minutes: int


@dataclass
class RiskState:
    rounds: int = 0
    exposure: float = 0.0
    net_result: float = 0.0
    consecutive_losses: int = 0
    elapsed_minutes: float = 0.0
    daily_loss: float = 0.0
    data_interrupted: bool = False
    health_failed: bool = False
    manual_stop: bool = False


class RiskManager:
    def __init__(self, limits: RiskLimits):
        self.limits = limits

    def validate_config(self, *, stake: float, max_rounds: int, max_session_minutes: int, stop_loss: float, max_exposure: float, max_consecutive_losses: int) -> list[str]:
        errors: list[str] = []
        if stake <= 0:
            errors.append("stake must be > 0")
        if stake > self.limits.max_stake:
            errors.append(f"stake {stake} exceeds max_stake {self.limits.max_stake}")
        if max_rounds > self.limits.max_rounds_per_session:
            errors.append(f"max_rounds {max_rounds} exceeds max_rounds_per_session {self.limits.max_rounds_per_session}")
        if max_session_minutes > self.limits.max_session_minutes:
            errors.append(f"max_session_minutes {max_session_minutes} exceeds max_session_minutes {self.limits.max_session_minutes}")
        if stop_loss > self.limits.max_session_loss:
            errors.append(f"stop_loss {stop_loss} exceeds max_session_loss {self.limits.max_session_loss}")
        if max_exposure > self.limits.max_session_exposure:
            errors.append(f"max_exposure {max_exposure} exceeds max_session_exposure {self.limits.max_session_exposure}")
        if max_consecutive_losses > self.limits.max_consecutive_losses:
            errors.append(f"max_consecutive_losses {max_consecutive_losses} exceeds max_consecutive_losses {self.limits.max_consecutive_losses}")
        return errors

    def check(self, state: RiskState) -> Optional[str]:
        if state.manual_stop:
            return "manual_stop"
        if state.data_interrupted:
            return "data_interrupted"
        if state.health_failed:
            return "health_check_failed"
        if state.rounds >= self.limits.max_rounds_per_session:
            return "max_rounds_reached"
        if state.exposure >= self.limits.max_session_exposure:
            return "max_session_exposure_reached"
        if (-state.net_result) >= self.limits.max_session_loss:
            return "max_session_loss_reached"
        if state.daily_loss >= self.limits.max_daily_loss:
            return "max_daily_loss_reached"
        if state.consecutive_losses >= self.limits.max_consecutive_losses:
            return "max_consecutive_losses_reached"
        if state.elapsed_minutes >= self.limits.max_session_minutes:
            return "max_session_minutes_reached"
        return None
