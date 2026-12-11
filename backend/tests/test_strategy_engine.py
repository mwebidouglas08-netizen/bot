
from app.services.strategy_engine import simulate_strategy, generate_random_rounds
from app.services.risk_manager import RiskLimits


def limits():
    return RiskLimits(
        max_stake=100,
        max_session_exposure=1000,
        max_session_loss=200,
        max_daily_loss=500,
        max_consecutive_losses=10,
        max_rounds_per_session=500,
        max_session_minutes=120,
    )


def test_simulation_is_deterministic_for_same_input():
    mults = [1.1, 2.0, 1.0, 3.0, 1.2, 1.8]
    cfg = {"name": "t", "base_stake": 1.0, "cashout_target": 1.5, "max_rounds": 10, "stop_loss": 100, "max_exposure": 1000}
    a = simulate_strategy(multipliers=mults, strategy=cfg, risk_limits=limits(), starting_bankroll=100)
    b = simulate_strategy(multipliers=mults, strategy=cfg, risk_limits=limits(), starting_bankroll=100)
    assert a["summary"] == b["summary"]
    assert a["bets"] == b["bets"]


def test_stop_loss_enforced():
    mults = [1.0] * 100
    cfg = {"name": "loss", "base_stake": 10.0, "cashout_target": 2.0, "max_rounds": 100, "stop_loss": 25, "max_exposure": 1000, "max_consecutive_losses": 10}
    r = simulate_strategy(multipliers=mults, strategy=cfg, risk_limits=limits(), starting_bankroll=100)
    assert r["summary"]["net_result"] <= -20
    assert r["summary"]["stop_reason"] in ("stop_loss", "max_session_loss_reached", "max_consecutive_losses_reached")


def test_risk_manager_rejects_excessive_stake():
    mults = [2.0, 2.0]
    cfg = {"name": "bad", "base_stake": 999, "cashout_target": 1.5, "max_rounds": 2, "stop_loss": 10, "max_exposure": 100}
    r = simulate_strategy(multipliers=mults, strategy=cfg, risk_limits=limits(), starting_bankroll=100)
    assert r["summary"]["stop_reason"].startswith("invalid_config")


def test_generated_rounds_shape():
    r = generate_random_rounds(20, seed=1)
    assert len(r) == 20
    assert all(x >= 1.0 for x in r)


def test_simulation_preserves_supplied_historical_round_identifiers():
    cfg = {"name": "ids", "base_stake": 1, "cashout_target": 1.5, "max_rounds": 2,
           "stop_loss": 20, "max_exposure": 20}
    result = simulate_strategy(
        multipliers=[2.0, 1.0],
        strategy=cfg,
        risk_limits=limits(),
        starting_bankroll=20,
        round_ids=["feed-round-a", "feed-round-b"],
    )
    assert [bet["round_id"] for bet in result["bets"]] == ["feed-round-a", "feed-round-b"]


def test_monetary_results_use_decimal_cent_rounding():
    cfg = {
        "name": "decimal",
        "base_stake": "0.10",
        "cashout_target": "1.50",
        "max_rounds": 1,
        "stop_loss": 10,
        "max_exposure": 10,
    }
    result = simulate_strategy(
        multipliers=[2.0],
        strategy=cfg,
        risk_limits=limits(),
        starting_bankroll=1.0,
    )
    assert result["bets"][0]["payout"] == 0.15
    assert result["bets"][0]["profit"] == 0.05
    assert result["bets"][0]["bankroll_after"] == 1.05
