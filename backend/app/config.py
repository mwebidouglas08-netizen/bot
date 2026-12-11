
from __future__ import annotations

import os
from functools import lru_cache
from typing import List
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
    admin_username: str = "admin"
    admin_password: str = "change-me-strong-password"
    database_url: str = "sqlite:///./data/aviator.db"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"

    real_money_enabled: bool = False
    authorized_operator_api_base_url: str = ""
    authorized_operator_api_key: str = ""
    monitor_source: str = "simulated"  # simulated | import | authorized_api
    monitor_poll_seconds: float = 2.0

    max_stake: float = 100.0
    max_session_exposure: float = 1000.0
    max_session_loss: float = 200.0
    max_daily_loss: float = 500.0
    max_consecutive_losses: int = 10
    max_rounds_per_session: int = 500
    max_session_minutes: int = 120

    rate_limit_per_minute: int = 120

    @model_validator(mode="after")
    def require_production_secret_strength(self):
        if self.app_env.lower() == "production" and len(self.secret_key.encode("utf-8")) < 32:
            raise ValueError("SECRET_KEY must contain at least 32 bytes in production")
        if os.getenv("VERCEL") == "1" and self.database_url.lower().startswith("sqlite"):
            raise ValueError("Vercel serverless runtime requires a durable external DATABASE_URL; SQLite files are ephemeral")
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
