from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_URL = f"sqlite:///{(PROJECT_ROOT / 'wifi_continuity.db').as_posix()}"
DEFAULT_SECRET_KEY = "dev-only-change-me-please-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = DEFAULT_DATABASE_URL
    cors_origins: str = "http://localhost:5173"
    telemetry_stale_seconds: int = 90
    degraded_latency_ms: float = 300
    sla_target_percent: float = 99.5
    secret_key: str = DEFAULT_SECRET_KEY
    session_ttl_seconds: int = 43200
    watchdog_interval_seconds: int = 30
    retention_days: int = 90
    admin_email: str | None = None
    admin_password: str | None = None


def assert_secure_secret(settings: Settings) -> None:
    if settings.environment.lower() == "production" and settings.secret_key == DEFAULT_SECRET_KEY:
        raise RuntimeError("SECRET_KEY debe cambiarse antes de ejecutar en producción")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    assert_secure_secret(settings)
    return settings
