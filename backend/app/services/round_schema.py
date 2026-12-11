from __future__ import annotations
from typing import Optional

from dataclasses import dataclass

from sqlalchemy import inspect
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class RoundReadColumns:
    round_id: str
    multiplier: str
    status: str
    timestamp: str
    source: str
    source_timestamp: Optional[str]


def resolve_round_read_columns(db: Session) -> RoundReadColumns:
    """Map the current Supabase rounds schema and the legacy local schema."""
    names = {column["name"] for column in inspect(db.get_bind()).get_columns("rounds")}
    if "external_round_id" in names:
        return RoundReadColumns(
            round_id="external_round_id",
            multiplier="crash_multiplier",
            status="round_status",
            timestamp="COALESCE(source_timestamp, received_at, created_at)",
            source="source_type",
            source_timestamp="source_timestamp",
        )
    return RoundReadColumns(
        round_id="round_id",
        multiplier="multiplier",
        status="status",
        timestamp="timestamp",
        source="source",
        source_timestamp="timestamp",
    )
