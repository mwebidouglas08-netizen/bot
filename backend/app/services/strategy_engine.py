from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Optional, Dict, List

from .risk_manager import RiskLimits, RiskManager, RiskState


def _money(v: Any) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)


def _pct(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _mult(v: Any) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)


def generate_random_rounds(count: int, seed: Optional[int] = None) -> List[float]:
    # Kept only for isolated internal tests; not exposed by API.
    import random
    rng = random.Random(seed)
    out: list[float] = []
    for _ in range(count):
        u = max(1e-9, 1.0 - rng.random())
        m = min(1000.0, 0.99 / u)
        m = (int(m * 100) / 100.0) * 0.97
        m = int(m * 100) / 100.0
        out.append(max(1.0, m))
    return out


def simulate_strategy(
    *,
    multipliers: List[float],
    strategy: dict[str, Any],
    risk_limits: RiskLimits,
    starting_bankroll: float = 1000.0,
    assumption_note: Optional[str] = None,
) -> Dict[str, Any]:
    name = str(strategy.get("name", "strategy"))
    base_stake = _money(strategy.get("base_stake", 1.0))
    cashout_target = Decimal(str(strategy.get("cashout_target", 1.5)))
    use_variable = bool(strategy.get("use_variable_cashout", False))
    var_low = Decimal(str(strategy.get("variable_cashout_low", max(1.01, float(cashout_target) - 0.2))))
    var_high = Decimal(str(strategy.get("variable_cashout_high", float(cashout_target) + 0.5)))
    stop_loss = _money(strategy.get("stop_loss", risk_limits.max_session_loss))
    stop_win = _money(strategy.get("stop_win", 10**9))
    max_rounds = int(strategy.get("max_rounds", min(len(multipliers), risk_limits.max_rounds_per_session)))
    max_session_minutes = int(strategy.get("max_session_minutes", risk_limits.max_session_minutes))
    max_exposure = _money(strategy.get("max_exposure", risk_limits.max_session_exposure))
    max_consecutive_losses = int(strategy.get("max_consecutive_losses", risk_limits.max_consecutive_losses))
    cooldown_after_loss = int(strategy.get("cooldown_after_loss", 0))
    martingale = Decimal(str(strategy.get("martingale_multiplier", 1.0)))
    reset_on_win = bool(strategy.get("reset_stake_on_win", True))

    rm = RiskManager(risk_limits)
    config_errors = rm.validate_config(
        stake=float(base_stake),
        max_rounds=max_rounds,
        max_session_minutes=max_session_minutes,
        stop_loss=float(stop_loss),
        max_exposure=float(max_exposure),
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
                "ending_bankroll": float(_money(starting_bankroll)),
                "stop_reason": "invalid_config: " + "; ".join(config_errors),
                "by_time_period": {},
                "assumptions": _assumptions(assumption_note),
                "disclaimer": _disclaimer(),
            },
            "bets": [],
        }

    bankroll = _money(starting_bankroll)
    starting = bankroll
    peak = bankroll
    max_dd = Decimal("0.00")
    max_dd_pct = Decimal("0.00")
    wins = 0
    losses = 0
    gross_winnings = Decimal("0.00")
    gross_losses = Decimal("0.00")
    exposure = Decimal("0.00")
    consecutive_losses = 0
    longest_losing_streak = 0
    current_stake = base_stake
    cooldown = 0
    stop_reason = "completed"
    bets: List[Dict[str, Any]] = []
    by_period: Dict[str, Dict[str, float]] = {}

    state = RiskState()
    minutes_per_round = 0.5
    rounds_to_run = min(len(multipliers), max_rounds, risk_limits.max_rounds_per_session)
    for i in range(rounds_to_run):
        state.rounds = i
        state.exposure = float(exposure)
        state.net_result = float(bankroll - starting)
        state.consecutive_losses = consecutive_losses
        state.elapsed_minutes = i * minutes_per_round
        state.daily_loss = float(max(Decimal("0.00"), -(bankroll - starting)))
        reason = rm.check(state)
        if reason:
            stop_reason = reason
            break

        net = bankroll - starting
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
            continue

        actual = _mult(multipliers[i])
        if actual < Decimal("1.0000"):
            actual = Decimal("1.0000")
        target = var_high if (use_variable and consecutive_losses > 0) else (var_low if use_variable else cashout_target)
        if target < Decimal("1.01"):
            target = Decimal("1.01")

        stake = min(current_stake, _money(risk_limits.max_stake), bankroll)
        if stake <= Decimal("0.00"):
            stop_reason = "bankroll_depleted"
            break

        cashed_out = actual >= target
        payout = _money(stake * target) if cashed_out else Decimal("0.00")
        profit = _money(payout - stake)
        bankroll = _money(bankroll + profit)
        exposure = _money(exposure + stake)
        if cashed_out:
            gross_winnings = _money(gross_winnings + payout)
            wins += 1
            consecutive_losses = 0
            current_stake = base_stake if reset_on_win else stake
        else:
            gross_losses = _money(gross_losses + stake)
            losses += 1
            consecutive_losses += 1
            longest_losing_streak = max(longest_losing_streak, consecutive_losses)
            current_stake = min(_money(stake * martingale), _money(risk_limits.max_stake))
            cooldown = cooldown_after_loss

        peak = max(peak, bankroll)
        dd = _money(peak - bankroll)
        dd_pct = _pct((dd / peak * Decimal("100")) if peak > 0 else Decimal("0"))
        max_dd = max(max_dd, dd)
        max_dd_pct = max(max_dd_pct, dd_pct)

        period = f"block_{(i // 50) + 1}"
        bp = by_period.setdefault(period, {"bets": 0, "wins": 0, "losses": 0, "net": 0.0, "exposure": 0.0})
        bp["bets"] += 1
        bp["wins"] += 1 if cashed_out else 0
        bp["losses"] += 0 if cashed_out else 1
        bp["net"] = float(_money(Decimal(str(bp["net"])) + profit))
        bp["exposure"] = float(_money(Decimal(str(bp["exposure"])) + stake))

        bets.append({
            "round_id": str(i + 1),
            "stake": float(stake),
            "cashout_target": float(_pct(target)),
            "actual_multiplier": float(actual),
            "cashed_out": bool(cashed_out),
            "payout": float(payout),
            "profit": float(profit),
            "bankroll_after": float(bankroll),
        })

        net = bankroll - starting
        state.rounds = i + 1
        state.exposure = float(exposure)
        state.net_result = float(net)
        state.consecutive_losses = consecutive_losses
        state.elapsed_minutes = (i + 1) * minutes_per_round
        state.daily_loss = float(max(Decimal("0.00"), -net))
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
        if rounds_to_run == 0:
            stop_reason = "no_rounds"

    bets_placed = len(bets)
    net_result = bankroll - starting
    roi = (net_result / exposure * Decimal("100")) if exposure > 0 else Decimal("0")
    summary = {
        "strategy_name": name,
        "rounds_simulated": rounds_to_run,
        "bets_placed": bets_placed,
        "wins": wins,
        "losses": losses,
        "gross_winnings": float(_money(gross_winnings)),
        "gross_losses": float(_money(gross_losses)),
        "net_result": float(_money(net_result)),
        "roi_percent": float(_pct(roi)),
        "max_drawdown": float(_money(max_dd)),
        "max_drawdown_percent": float(_pct(max_dd_pct)),
        "longest_losing_streak": longest_losing_streak,
        "total_exposure": float(_money(exposure)),
        "ending_bankroll": float(_money(bankroll)),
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
