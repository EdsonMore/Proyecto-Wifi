from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = f"sqlite:///{(PROJECT_ROOT / 'wifi_continuity.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = DEFAULT_DATABASE_URL
    cors_origins: str = "http://localhost:5173"
    telemetry_stale_seconds: int = 90
    degraded_latency_ms: float = 300
    secret_key: str = "dev-only-change-me-please-0123456789"
    session_ttl_seconds: int = 43200
    watchdog_interval_seconds: int = 30
    admin_email: str | None = None
    admin_password: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
