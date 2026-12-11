from __future__ import annotations

import random
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Optional, Dict, List

from .risk_manager import RiskLimits, RiskManager, RiskState

_CENT = Decimal("0.01")


def _decimal(value: Any, default: str = "0") -> Decimal:
    if value is None:
        return Decimal(default)
    return Decimal(str(value))


def _money(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _round2(value: Decimal | float) -> float:
    return float(_money(value if isinstance(value, Decimal) else _decimal(value)))


def generate_random_rounds(count: int, seed: Optional[int] = None) -> List[float]:
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(count):
        # Heavy-tailed crash-like distribution for simulation only (NOT a prediction model).
        u = max(1e-9, 1.0 - rng.random())
        m = 0.99 / u
        m = max(1.0, min(m, 1000.0))
        out.append(max(1.0, math_floor2(m * 0.97)))
    return out


def math_floor2(value: float) -> float:
    import math
    return math.floor(value * 100.0) / 100.0


def simulate_strategy(
    *,
    multipliers: List[float],
    strategy: dict[str, Any],
    risk_limits: RiskLimits,
    starting_bankroll: float = 1000.0,
    assumption_note: Optional[str] = None,
    round_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Run a deterministic simulation with Decimal arithmetic for monetary values."""
    name = str(strategy.get("name", "strategy"))
    base_stake = _money(_decimal(strategy.get("base_stake", 1.0)))
    cashout_target = _decimal(strategy.get("cashout_target", 1.5))
    use_variable = bool(strategy.get("use_variable_cashout", False))
    var_low = _decimal(strategy.get("variable_cashout_low", max(1.01, float(cashout_target) - 0.2)))
    var_high = _decimal(strategy.get("variable_cashout_high", float(cashout_target) + 0.5))
    stop_loss = _money(_decimal(strategy.get("stop_loss", risk_limits.max_session_loss)))
    stop_win = _money(_decimal(strategy.get("stop_win", 10**9)))
    max_rounds = int(strategy.get("max_rounds", min(len(multipliers), risk_limits.max_rounds_per_session)))
    max_session_minutes = int(strategy.get("max_session_minutes", risk_limits.max_session_minutes))
    max_exposure = _money(_decimal(strategy.get("max_exposure", risk_limits.max_session_exposure)))
    max_consecutive_losses = int(strategy.get("max_consecutive_losses", risk_limits.max_consecutive_losses))
    cooldown_after_loss = int(strategy.get("cooldown_after_loss", 0))
    martingale = _decimal(strategy.get("martingale_multiplier", 1.0))
    reset_on_win = bool(strategy.get("reset_stake_on_win", True))
    bankroll_start = _money(_decimal(starting_bankroll))
    max_stake = _money(_decimal(risk_limits.max_stake))
    max_total_exposure = _money(_decimal(risk_limits.max_session_exposure))
    max_total_loss = _money(_decimal(risk_limits.max_session_loss))
    max_daily_loss = _money(_decimal(risk_limits.max_daily_loss))

    rm = RiskManager(risk_limits)
    config_errors = rm.validate_config(
        stake=float(base_stake),
        max_rounds=max_rounds,
        max_session_minutes=max_session_minutes,
        stop_loss=float(stop_loss),
        max_exposure=float(max_exposure),
        max_consecutive_losses=max_consecutive_losses,
    )
    if base_stake <= 0:
        config_errors.append("stake must be > 0")
    if cashout_target <= 1 or (use_variable and (var_low <= 1 or var_high <= 1)):
        config_errors.append("cashout targets must be > 1")
    if stop_win <= 0 or bankroll_start <= 0:
        config_errors.append("stop_win and starting bankroll must be > 0")

    if config_errors:
        return {
            "summary": {
                "strategy_name": name, "rounds_simulated": 0, "bets_placed": 0,
                "wins": 0, "losses": 0, "gross_winnings": 0.0, "gross_losses": 0.0,
                "net_result": 0.0, "roi_percent": 0.0, "max_drawdown": 0.0,
                "max_drawdown_percent": 0.0, "longest_losing_streak": 0,
                "total_exposure": 0.0, "ending_bankroll": _round2(bankroll_start),
                "stop_reason": "invalid_config: " + "; ".join(dict.fromkeys(config_errors)),
                "by_time_period": {}, "assumptions": _assumptions(assumption_note),
                "disclaimer": _disclaimer(),
            },
            "bets": [],
        }

    bankroll = bankroll_start
    peak = bankroll
    max_drawdown = Decimal("0")
    max_drawdown_percent = Decimal("0")
    wins = losses = rounds_seen = 0
    gross_winnings = gross_losses = exposure = Decimal("0")
    consecutive_losses = longest_losing_streak = 0
    current_stake = base_stake
    cooldown = 0
    stop_reason = "completed"
    bets: List[Dict[str, Any]] = []
    by_period: Dict[str, Dict[str, float]] = {}
    minutes_per_round = 0.5
    rounds_to_run = min(len(multipliers), max_rounds, risk_limits.max_rounds_per_session)

    for index in range(rounds_to_run):
        rounds_seen += 1
        net = _money(bankroll - bankroll_start)
        elapsed_minutes = index * minutes_per_round

        # Exact boundary checks for monetary limits, alongside the shared risk rules.
        if index >= risk_limits.max_rounds_per_session:
            stop_reason = "max_rounds_reached"
            break
        if exposure >= max_total_exposure:
            stop_reason = "max_session_exposure_reached"
            break
        if -net >= max_total_loss:
            stop_reason = "max_session_loss_reached"
            break
        if max(Decimal("0"), -net) >= max_daily_loss:
            stop_reason = "max_daily_loss_reached"
            break
        if consecutive_losses >= risk_limits.max_consecutive_losses:
            stop_reason = "max_consecutive_losses_reached"
            break
        if elapsed_minutes >= risk_limits.max_session_minutes:
            stop_reason = "max_session_minutes_reached"
            break

        state = RiskState(
            rounds=index,
            exposure=float(exposure),
            net_result=float(net),
            consecutive_losses=consecutive_losses,
            elapsed_minutes=elapsed_minutes,
            daily_loss=float(max(Decimal("0"), -net)),
        )
        reason = rm.check(state)
        if reason:
            stop_reason = reason
            break
        if net <= -stop_loss:
            stop_reason = "stop_loss"
            break
        if net >= stop_win:
            stop_reason = "stop_win"
            break
        if exposure >= max_exposure:
            stop_reason = "max_exposure"
            break
        if consecutive_losses >= max_consecutive_losses:
            stop_reason = "max_consecutive_losses"
            break

        if cooldown > 0:
            cooldown -= 1
            continue

        actual = _decimal(multipliers[index])
        if actual < 1:
            actual = Decimal("1")
        target = (var_high if consecutive_losses > 0 else var_low) if use_variable else cashout_target
        target = max(Decimal("1.01"), target)
        stake = min(current_stake, max_stake, bankroll)
        stake = _money(stake)
        if stake <= 0:
            stop_reason = "bankroll_depleted"
            break

        cashed_out = actual >= target
        payout = _money(stake * target) if cashed_out else Decimal("0")
        profit = _money(payout - stake) if cashed_out else -stake
        bankroll = _money(bankroll + profit)
        exposure = _money(exposure + stake)
        gross_winnings = _money(gross_winnings + (payout if cashed_out else Decimal("0")))
        gross_losses = _money(gross_losses + (stake if not cashed_out else Decimal("0")))

        if cashed_out:
            wins += 1
            consecutive_losses = 0
            current_stake = base_stake if reset_on_win else stake
        else:
            losses += 1
            consecutive_losses += 1
            longest_losing_streak = max(longest_losing_streak, consecutive_losses)
            current_stake = min(_money(stake * martingale), max_stake)
            cooldown = cooldown_after_loss

        peak = max(peak, bankroll)
        drawdown = _money(peak - bankroll)
        drawdown_percent = (drawdown / peak * Decimal("100")) if peak > 0 else Decimal("0")
        max_drawdown = max(max_drawdown, drawdown)
        max_drawdown_percent = max(max_drawdown_percent, drawdown_percent)

        period = f"block_{(index // 50) + 1}"
        bucket = by_period.setdefault(period, {"bets": 0, "wins": 0, "losses": 0, "net": 0.0, "exposure": 0.0})
        bucket["bets"] += 1
        bucket["wins"] += int(cashed_out)
        bucket["losses"] += int(not cashed_out)
        bucket["net"] = _round2(_decimal(bucket["net"]) + profit)
        bucket["exposure"] = _round2(_decimal(bucket["exposure"]) + stake)

        bets.append({
            "round_id": str(round_ids[index]) if round_ids and index < len(round_ids) else str(index + 1),
            "stake": _round2(stake),
            "cashout_target": float(target),
            "actual_multiplier": float(actual),
            "cashed_out": bool(cashed_out),
            "payout": _round2(payout),
            "profit": _round2(profit),
            "bankroll_after": _round2(bankroll),
        })

        post_net = _money(bankroll - bankroll_start)
        if post_net <= -stop_loss:
            stop_reason = "stop_loss"
            break
        if post_net >= stop_win:
            stop_reason = "stop_win"
            break
        if -post_net >= max_total_loss:
            stop_reason = "max_session_loss_reached"
            break
        if -post_net >= max_daily_loss:
            stop_reason = "max_daily_loss_reached"
            break
        if consecutive_losses >= max_consecutive_losses:
            stop_reason = "max_consecutive_losses"
            break

    if not multipliers:
        stop_reason = "no_rounds"
    net_result = _money(bankroll - bankroll_start)
    roi = (net_result / exposure * Decimal("100")) if exposure > 0 else Decimal("0")
    summary = {
        "strategy_name": name,
        "rounds_simulated": rounds_seen,
        "bets_placed": len(bets),
        "wins": wins,
        "losses": losses,
        "gross_winnings": _round2(gross_winnings),
        "gross_losses": _round2(gross_losses),
        "net_result": _round2(net_result),
        "roi_percent": _round2(roi),
        "max_drawdown": _round2(max_drawdown),
        "max_drawdown_percent": _round2(max_drawdown_percent),
        "longest_losing_streak": longest_losing_streak,
        "total_exposure": _round2(exposure),
        "ending_bankroll": _round2(bankroll),
        "stop_reason": stop_reason,
        "by_time_period": by_period,
        "assumptions": _assumptions(assumption_note),
        "disclaimer": _disclaimer(),
    }
    return {"summary": summary, "bets": bets}


def _assumptions(extra: Optional[str] = None) -> List[str]:
    base = [
        "Simulation only; no real bets placed.",
        "Each round is treated as an independent historical/simulated outcome.",
        "Assumed average round duration: 30 seconds (for session-duration estimates).",
        "No network latency, slippage, or rejected-bet modelling beyond deterministic rules.",
        "Cashout is treated as successful only when actual multiplier >= target.",
        "Historical/backtest performance does NOT predict future crash points or profitability.",
    ]
    if extra:
        base.append(extra)
    return base


def _disclaimer() -> str:
    return (
        "SIMULATION ONLY. Aviator/crash outcomes are unpredictable. "
        "This tool does not predict future crash points and does not guarantee profit."
    )
