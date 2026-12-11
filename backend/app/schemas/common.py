from __future__ import annotations
from datetime import datetime
from typing import Any, Optional, List, Literal, Dict, Union
from pydantic import BaseModel, Field, ConfigDict


class HealthResponse(BaseModel):
    status: str
    app: str
    env: str
    timestamp: datetime
    real_money_enabled: bool
    real_money_ready: bool
    real_money_guard_reason: str


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class RoundCreate(BaseModel):
    round_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")
    timestamp: Optional[datetime] = None
    multiplier: Optional[float] = Field(default=None, ge=1.0, le=1000000.0)
    status: Literal["bet", "run", "end", "completed", "unknown"] = "completed"
    source: Literal["authorized_live", "historical_import", "simulation", "imported", "import", "unknown"] = "historical_import"
    raw_payload: Optional[Dict[str, Any]] = None


class RoundOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: Union[int, str]
    round_id: str
    timestamp: datetime
    multiplier: Optional[float]
    status: str
    source: str


class FairnessVerifyRequest(BaseModel):
    round_id: Optional[str] = None
    server_seed: Optional[str] = None
    server_seed_hash: Optional[str] = None
    client_seeds: Optional[List[str]] = None
    nonce: Optional[int] = None
    combined_hash: Optional[str] = None
    hex_value: Optional[str] = None
    decimal_value: Optional[str] = None
    recorded_multiplier: Optional[float] = Field(default=None, ge=1.0)
    algorithm: Literal[
        "auto",
        "spribe_sha512_52bit_3pct",
        "spribe_sha512_52bit_no_edge",
        "sha256_first8_hex_dec_mod",
        "insufficient_data"
    ] = "auto"
    house_edge_percent: float = Field(default=3.0, ge=0.0, le=20.0)


class FairnessVerifyResponse(BaseModel):
    round_id: Optional[str]
    server_seed_hash: Optional[str]
    server_seed_commitment_valid: Optional[bool]
    combined_hash: Optional[str]
    hex_value: Optional[str]
    decimal_value: Optional[str]
    calculated_multiplier: Optional[float]
    recorded_multiplier: Optional[float]
    matches_recorded: Optional[bool]
    algorithm: str
    verification_status: str
    verification_notes: str


class StrategyConfig(BaseModel):
    name: str = Field(default="conservative-fixed", max_length=128)
    base_stake: float = Field(default=1.0, gt=0)
    cashout_target: float = Field(default=1.5, gt=1.0)
    use_variable_cashout: bool = False
    variable_cashout_low: float = Field(default=1.3, gt=1.0)
    variable_cashout_high: float = Field(default=2.0, gt=1.0)
    stop_loss: float = Field(default=50.0, gt=0)
    stop_win: float = Field(default=50.0, gt=0)
    max_rounds: int = Field(default=200, gt=0, le=100000)
    max_session_minutes: int = Field(default=60, gt=0, le=1440)
    max_exposure: float = Field(default=500.0, gt=0)
    max_consecutive_losses: int = Field(default=10, gt=0, le=10000)
    cooldown_after_loss: int = Field(default=0, ge=0, le=1000)
    martingale_multiplier: float = Field(default=1.0, ge=1.0, le=10.0)
    reset_stake_on_win: bool = True


class SimulationRequest(BaseModel):
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    rounds: Optional[List[float]] = None
    round_count: int = Field(default=200, ge=1, le=100000)
    source: Literal["stored", "provided"] = "stored"
    source_filter: Optional[Literal["authorized_live", "historical_import", "simulation", "unknown"]] = None
    starting_bankroll: float = Field(default=1000.0, gt=0)
    seed: Optional[int] = None
    save_session: bool = True


class SimulationBetOut(BaseModel):
    round_id: str
    stake: float
    cashout_target: float
    actual_multiplier: float
    cashed_out: bool
    payout: float
    profit: float
    bankroll_after: float


class SimulationSummary(BaseModel):
    strategy_name: str
    rounds_simulated: int
    bets_placed: int
    wins: int
    losses: int
    gross_winnings: float
    gross_losses: float
    net_result: float
    roi_percent: float
    max_drawdown: float
    max_drawdown_percent: float
    longest_losing_streak: int
    total_exposure: float
    ending_bankroll: float
    stop_reason: str
    by_time_period: Dict[str, Any]
    assumptions: List[str]
    disclaimer: str
    dataset: Optional[Dict[str, Any]] = None


class SimulationResponse(BaseModel):
    session_id: Optional[Union[str, int]]
    summary: SimulationSummary
    bets: List[SimulationBetOut]


class SettingsOut(BaseModel):
    app_name: str
    app_env: str
    monitor_source: str
    real_money_enabled: bool
    real_money_ready: bool
    real_money_guard_reason: str
    max_stake: float
    max_session_exposure: float
    max_session_loss: float
    max_daily_loss: float
    max_consecutive_losses: int
    max_rounds_per_session: int
    max_session_minutes: int


class SettingsUpdate(BaseModel):
    monitor_source: Optional[Literal["simulated", "import", "authorized_api"]] = None
    max_stake: Optional[float] = Field(default=None, gt=0)
    max_session_exposure: Optional[float] = Field(default=None, gt=0)
    max_session_loss: Optional[float] = Field(default=None, gt=0)
    max_daily_loss: Optional[float] = Field(default=None, gt=0)
    max_consecutive_losses: Optional[int] = Field(default=None, gt=0)
    max_rounds_per_session: Optional[int] = Field(default=None, gt=0)
    max_session_minutes: Optional[int] = Field(default=None, gt=0)
