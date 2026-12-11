
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Optional, Dict, List

from .risk_manager import RiskLimits, RiskManager, RiskState


def _round2(v: float) -> float:
    return float(round(v, 2))


def generate_random_rounds(count: int, seed: Optional[int] = None) -> List[float]:
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(count):
        # Heavy-tailed crash-like distribution for simulation only (NOT a prediction model).
        u = max(1e-9, 1.0 - rng.random())
        # Inverse-like tail with house-edge-shaped floor.
        m = 0.99 / u
        m = max(1.0, min(m, 1000.0))
        # Apply 3% edge-like haircut and floor to 2 decimals
        m = math_floor2(m * 0.97)
        if m < 1.0:
            m = 1.0
        out.append(m)
    return out


def math_floor2(v: float) -> float:
    import math
    return math.floor(v * 100.0) / 100.0


def simulate_strategy(
    *,
    multipliers: List[float],
    strategy: dict[str, Any],
    risk_limits: RiskLimits,
    starting_bankroll: float = 1000.0,
    assumption_note: Optional[str] = None,
) -> Dict[str, Any]:
    name = str(strategy.get("name", "strategy"))
    base_stake = float(strategy.get("base_stake", 1.0))
    cashout_target = float(strategy.get("cashout_target", 1.5))
    use_variable = bool(strategy.get("use_variable_cashout", False))
    var_low = float(strategy.get("variable_cashout_low", max(1.01, cashout_target - 0.2)))
    var_high = float(strategy.get("variable_cashout_high", cashout_target + 0.5))
    stop_loss = float(strategy.get("stop_loss", risk_limits.max_session_loss))
    stop_win = float(strategy.get("stop_win", 10**9))
    max_rounds = int(strategy.get("max_rounds", min(len(multipliers), risk_limits.max_rounds_per_session)))
    max_session_minutes = int(strategy.get("max_session_minutes", risk_limits.max_session_minutes))
    max_exposure = float(strategy.get("max_exposure", risk_limits.max_session_exposure))
    max_consecutive_losses = int(strategy.get("max_consecutive_losses", risk_limits.max_consecutive_losses))
    cooldown_after_loss = int(strategy.get("cooldown_after_loss", 0))
    martingale = float(strategy.get("martingale_multiplier", 1.0))
    reset_on_win = bool(strategy.get("reset_stake_on_win", True))

    rm = RiskManager(risk_limits)
    config_errors = rm.validate_config(
        stake=base_stake,
        max_rounds=max_rounds,
        max_session_minutes=max_session_minutes,
        stop_loss=stop_loss,
        max_exposure=max_exposure,
        max_consecutive_losses=max_consecutive_losses,
    )
    if config_errors:
        return {
            "summary": {
                "strategy_name": name,
                "rounds_simulated": 0,
                "bets_placed": 0,
                "wins": 0,
                "losses": 0,
                "gross_winnings": 0.0,
                "gross_losses": 0.0,
                "net_result": 0.0,
                "roi_percent": 0.0,
                "max_drawdown": 0.0,
                "max_drawdown_percent": 0.0,
                "longest_losing_streak": 0,
                "total_exposure": 0.0,
                "ending_bankroll": _round2(starting_bankroll),
                "stop_reason": "invalid_config: " + "; ".join(config_errors),
                "by_time_period": {},
                "assumptions": _assumptions(assumption_note),
                "disclaimer": _disclaimer(),
            },
            "bets": [],
        }

    bankroll = float(starting_bankroll)
    peak = bankroll
    max_dd = 0.0
    max_dd_pct = 0.0
    wins = 0
    losses = 0
    gross_winnings = 0.0
    gross_losses = 0.0
    exposure = 0.0
    consecutive_losses = 0
    longest_losing_streak = 0
    current_stake = base_stake
    cooldown = 0
    stop_reason = "completed"
    bets: List[Dict[str, Any]] = []
    by_period: Dict[str, Dict[str, float]] = {}

    state = RiskState()
    # realistic assumption: ~30s per round
    minutes_per_round = 0.5

    rounds_to_run = min(len(multipliers), max_rounds, risk_limits.max_rounds_per_session)
    for i in range(rounds_to_run):
        state.rounds = i
        state.exposure = exposure
        state.net_result = bankroll - starting_bankroll
        state.consecutive_losses = consecutive_losses
        state.elapsed_minutes = i * minutes_per_round
        state.daily_loss = max(0.0, -(bankroll - starting_bankroll))
        reason = rm.check(state)
        if reason:
            stop_reason = reason
            break

        # strategy/session stop conditions (also enforced by risk manager ceilings)
        net = bankroll - starting_bankroll
        if net <= -abs(stop_loss):
            stop_reason = "stop_loss"
            break
        if net >= abs(stop_win):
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
            # still count as a round elapsed for time limit
            continue

        actual = float(multipliers[i])
        if actual < 1.0:
            actual = 1.0
        # variable cashout alternates by recent loss/win to simulate configurable behaviour
        if use_variable:
            target = var_high if consecutive_losses > 0 else var_low
        else:
            target = cashout_target
        target = max(1.01, float(target))

        stake = min(current_stake, risk_limits.max_stake, bankroll)
        if stake <= 0:
            stop_reason = "bankroll_depleted"
            break

        cashed_out = actual >= target
        payout = stake * target if cashed_out else 0.0
        profit = payout - stake
        bankroll += profit
        exposure += stake
        gross_winnings += payout if cashed_out else 0.0
        gross_losses += stake if not cashed_out else 0.0
        if cashed_out:
            wins += 1
            consecutive_losses = 0
            current_stake = base_stake if reset_on_win else stake
        else:
            losses += 1
            consecutive_losses += 1
            longest_losing_streak = max(longest_losing_streak, consecutive_losses)
            current_stake = min(stake * martingale, risk_limits.max_stake)
            cooldown = cooldown_after_loss

        peak = max(peak, bankroll)
        dd = peak - bankroll
        dd_pct = (dd / peak * 100.0) if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
        max_dd_pct = max(max_dd_pct, dd_pct)

        period = f"block_{(i // 50) + 1}"  # deterministic period buckets
        bp = by_period.setdefault(period, {"bets": 0, "wins": 0, "losses": 0, "net": 0.0, "exposure": 0.0})
        bp["bets"] += 1
        bp["wins"] += 1 if cashed_out else 0
        bp["losses"] += 0 if cashed_out else 1
        bp["net"] = _round2(bp["net"] + profit)
        bp["exposure"] = _round2(bp["exposure"] + stake)

        bets.append({
            "round_id": str(i + 1),
            "stake": _round2(stake),
            "cashout_target": _round2(target),
            "actual_multiplier": _round2(actual),
            "cashed_out": bool(cashed_out),
            "payout": _round2(payout),
            "profit": _round2(profit),
            "bankroll_after": _round2(bankroll),
        })

        # post-bet stop checks
        net = bankroll - starting_bankroll
        state.rounds = i + 1
        state.exposure = exposure
        state.net_result = net
        state.consecutive_losses = consecutive_losses
        state.elapsed_minutes = (i + 1) * minutes_per_round
        state.daily_loss = max(0.0, -net)
        reason = rm.check(state)
        if reason:
            stop_reason = reason
            break
        if net <= -abs(stop_loss):
            stop_reason = "stop_loss"
            break
        if net >= abs(stop_win):
            stop_reason = "stop_win"
            break

    else:
        # loop completed without break
        if rounds_to_run == 0:
            stop_reason = "no_rounds"

    bets_placed = len(bets)
    net_result = bankroll - starting_bankroll
    roi = (net_result / exposure * 100.0) if exposure > 0 else 0.0
    summary = {
        "strategy_name": name,
        "rounds_simulated": rounds_to_run,
        "bets_placed": bets_placed,
        "wins": wins,
        "losses": losses,
        "gross_winnings": _round2(gross_winnings),
        "gross_losses": _round2(gross_losses),
        "net_result": _round2(net_result),
        "roi_percent": _round2(roi),
        "max_drawdown": _round2(max_dd),
        "max_drawdown_percent": _round2(max_dd_pct),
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
