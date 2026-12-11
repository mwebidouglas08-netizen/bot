from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session

from .config import get_settings


class DatabaseUnavailableError(RuntimeError):
    """Raised when durable persistence is not configured or cannot be reached."""


class Base(DeclarativeBase):
    pass


def _database_url() -> tuple[str | None, str | None]:
    settings = get_settings()
    configured_url = settings.database_url
    serverless = os.getenv("VERCEL") == "1"
    production = settings.app_env.lower() == "production"

    if not configured_url:
        if serverless or production:
            return None, "DATABASE_URL is not configured for this runtime."
        return "sqlite:///./data/aviator.db", None

    if configured_url.lower().startswith("sqlite") and (serverless or production):
        return None, "SQLite is restricted to isolated local development and tests."
    if not configured_url.lower().startswith(("postgresql://", "postgresql+psycopg2://", "postgres://")) and (serverless or production):
        return None, "Production DATABASE_URL must use PostgreSQL."
    return configured_url, None


def _create_engine() -> Engine | None:
    url, _ = _database_url()
    if url is None:
        return None
    connect_args = {}
    if url.startswith("sqlite"):
        if url.startswith("sqlite:///") and not url.endswith(":memory:"):
            db_path = url.replace("sqlite:///", "", 1)
            db_dir = os.path.dirname(db_path)
            if db_dir:
                os.makedirs(db_dir, exist_ok=True)
        connect_args = {"check_same_thread": False}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)


# Engine creation is optional and never attempts an ephemeral SQLite database in
# production. The app can therefore start in a degraded state and expose health.
engine: Engine | None = _create_engine()


def get_engine() -> Engine:
    global engine
    if engine is None:
        url, reason = _database_url()
        if reason or not url:
            raise DatabaseUnavailableError(reason or "Database is not configured.")
        try:
            engine = _create_engine()
        except Exception as exc:
            raise DatabaseUnavailableError("Database engine configuration is invalid.") from exc
    if engine is None:
        _, reason = _database_url()
        raise DatabaseUnavailableError(reason or "Database is not configured.")
    return engine


def database_status() -> dict[str, str]:
    try:
        db_engine = get_engine()
        with db_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "connected"}
    except DatabaseUnavailableError as exc:
        return {"status": "not_configured", "detail": str(exc)}
    except SQLAlchemyError:
        return {"status": "unavailable", "detail": "Database connection check failed."}
    except Exception:
        return {"status": "unavailable", "detail": "Database connection check failed."}


def SessionLocal() -> Session:
    return Session(bind=get_engine(), autoflush=False, autocommit=False, future=True)


def get_db() -> Iterator[Session]:
    db_engine = get_engine()
    try:
        with db_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise DatabaseUnavailableError("Database connection is unavailable.") from exc
    db = Session(bind=db_engine, autoflush=False, autocommit=False, future=True)
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
