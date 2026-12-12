from __future__ import annotations

import os
from functools import lru_cache
from typing import List, Optional
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Aviator Analysis Platform"
    app_env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    debug: bool = False
    secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    supabase_url: str = ""
    supabase_anon_key: str = ""
    admin_username: str = "admin"
    admin_password: str = "change-me-strong-password"
    # None means: use local SQLite only outside Vercel; production never infers a DB.
    database_url: Optional[str] = None
    supabase_db_url: str = ""
    postgres_url: str = ""
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"

    real_money_enabled: bool = False
    authorized_operator_api_base_url: str = ""
    authorized_operator_api_key: str = ""
    monitor_source: str = "import"
    monitor_poll_seconds: float = 2.0
    run_monitor_worker: bool = False

    # OdiBet read-only monitoring (worker -> API ingestion)
    odibet_worker_token: Optional[str] = None
    odibet_owner_user_id: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None

    max_stake: float = 100.0
    max_session_exposure: float = 1000.0
    max_session_loss: float = 200.0
    max_daily_loss: float = 500.0
    max_consecutive_losses: int = 10
    max_rounds_per_session: int = 500
    max_session_minutes: int = 120
    rate_limit_per_minute: int = 120

    @model_validator(mode="after")
    def infer_production_runtime(self):
        # Vercel's built-in runtime flag is not an application env var. Mark it as
        # production without making missing secrets prevent liveness diagnostics.
        if os.getenv("VERCEL") == "1" and not os.getenv("APP_ENV"):
            self.app_env = "production"
        # Accept common platform/Supabase aliases when DATABASE_URL is not set.
        if not self.database_url:
            for candidate in (self.supabase_db_url, self.postgres_url, os.getenv("SUPABASE_DB_URL", ""), os.getenv("POSTGRES_URL", ""), os.getenv("POSTGRES_PRISMA_URL", ""), os.getenv("DATABASE_URL_UNPOOLED", "")):
                if candidate and candidate.strip():
                    self.database_url = candidate.strip()
                    break
        # Normalize postgres:// for SQLAlchemy.
        if self.database_url and self.database_url.startswith("postgres://"):
            self.database_url = "postgresql://" + self.database_url[len("postgres://"):]
        return self

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def real_money_guard_reason(self) -> str:
        if not self.real_money_enabled:
            return "REAL_MONEY_ENABLED is false."
        if not self.authorized_operator_api_base_url:
            return "AUTHORIZED_OPERATOR_API_BASE_URL is not configured."
        if not self.authorized_operator_api_key:
            return "AUTHORIZED_OPERATOR_API_KEY is not configured."
        return ""

    @property
    def real_money_ready(self) -> bool:
        return self.real_money_guard_reason == ""


@lru_cache()
def get_settings() -> Settings:
    return Settings()


