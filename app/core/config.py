"""Configuración de la aplicación leída del entorno (.env)."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    # Conexión MySQL por partes (se arma la URL); DATABASE_URL completa tiene prioridad.
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "tutorela"
    db_password: str = ""
    db_name: str = "tutorela"
    # Base para pruebas de integración: vacía = no se usan pruebas contra MySQL.
    db_test_name: str = ""
    database_url: str = ""
    test_database_url: str | None = None
    secret_key: str = Field(default="dev-insecure-key-change-me", min_length=16)
    storage_root: Path = Path("./storage")
    timezone: str = "America/Bogota"
    access_token_hours: int = 8
    login_max_attempts: int = 5
    login_window_minutes: int = 15
    log_level: str = "INFO"

    @model_validator(mode="after")
    def _build_urls(self) -> "Settings":
        if not self.database_url:
            self.database_url = self._mysql_url(self.db_name)
        if not self.test_database_url and self.db_test_name:
            self.test_database_url = self._mysql_url(self.db_test_name)
        return self

    def _mysql_url(self, name: str) -> str:
        auth = quote_plus(self.db_user)
        if self.db_password:
            auth += ":" + quote_plus(self.db_password)
        return f"mysql+pymysql://{auth}@{self.db_host}:{self.db_port}/{name}?charset=utf8mb4"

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
