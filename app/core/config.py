"""Configuración de la aplicación leída del entorno (.env)."""

from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    database_url: str = "mysql+pymysql://tutorela:tutorela@localhost:3306/tutorela?charset=utf8mb4"
    test_database_url: str | None = None
    secret_key: str = Field(default="dev-insecure-key-change-me", min_length=16)
    storage_root: Path = Path("./storage")
    timezone: str = "America/Bogota"
    access_token_hours: int = 8
    login_max_attempts: int = 5
    login_window_minutes: int = 15
    log_level: str = "INFO"

    @property
    def is_development(self) -> bool:
        return self.environment.lower() in {"development", "dev", "test"}

    @property
    def docs_enabled(self) -> bool:
        return self.is_development

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@lru_cache
def get_settings() -> Settings:
    return Settings()
