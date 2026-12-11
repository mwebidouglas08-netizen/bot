
from __future__ import annotations

from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, Float, DateTime, Boolean, Text, ForeignKey, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


class Round(Base, TimestampMixin):
    __tablename__ = "rounds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    round_id: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    multiplier: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed", index=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    raw_payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    fairness: Mapped[Optional["FairnessRecord"]] = relationship(back_populates="round", uselist=False)


class FairnessRecord(Base, TimestampMixin):
    __tablename__ = "fairness_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    round_id: Mapped[str] = mapped_column(String(128), ForeignKey("rounds.round_id"), nullable=False, unique=True, index=True)
    server_seed: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    server_seed_hash: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    client_seeds_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    nonce: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    combined_hash: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    hex_value: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    decimal_value: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    calculated_multiplier: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    recorded_multiplier: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, default="INSUFFICIENT_DATA")
    verification_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    round: Mapped[Round] = relationship(back_populates="fairness")


class ServerSeedCommitment(Base, TimestampMixin):
    __tablename__ = "server_seed_commitments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_seed_hash: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    server_seed: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    revealed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class MonitoringEvent(Base):
    __tablename__ = "monitoring_events"
    __table_args__ = (
        UniqueConstraint("event_type", "round_id", "dedupe_key", name="uq_monitoring_event_dedupe"),
        Index("ix_monitoring_events_type_created", "event_type", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    round_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    dedupe_key: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class Strategy(Base, TimestampMixin):
    __tablename__ = "strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SimulationSession(Base, TimestampMixin):
    __tablename__ = "simulation_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    strategy_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("strategies.id"), nullable=True, index=True)
    strategy_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    rounds_simulated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    config_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    stop_reason: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    bets: Mapped[List["SimulationBet"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class SimulationBet(Base):
    __tablename__ = "simulation_bets"
    __table_args__ = (
        Index("ix_simulation_bets_session_round", "session_id", "round_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("simulation_sessions.id"), nullable=False, index=True)
    round_id: Mapped[str] = mapped_column(String(128), nullable=False)
    stake: Mapped[float] = mapped_column(Float, nullable=False)
    cashout_target: Mapped[float] = mapped_column(Float, nullable=False)
    actual_multiplier: Mapped[float] = mapped_column(Float, nullable=False)
    cashed_out: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    payout: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    profit: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    bankroll_after: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    session: Mapped[SimulationSession] = relationship(back_populates="bets")


class PerformanceReport(Base, TimestampMixin):
    __tablename__ = "performance_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("simulation_sessions.id"), nullable=True, index=True)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False, default="simulation")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class ApplicationUser(Base, TimestampMixin):
    __tablename__ = "application_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="admin")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    target: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    detail_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)
