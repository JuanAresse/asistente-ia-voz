from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Configuración del backend, validada al arrancar desde variables de entorno."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Vox"
    app_version: str = "0.1.0"
    database_url: str = "postgresql+asyncpg://vox:vox@localhost:5432/vox"
    cors_origins: str = "http://localhost:8080,http://localhost:5173"
    log_level: LogLevel = "INFO"

    @field_validator("database_url")
    @classmethod
    def _database_url_must_be_async_postgres(cls, value: str) -> str:
        if not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL debe empezar por postgresql+asyncpg://")
        return value

    @field_validator("cors_origins")
    @classmethod
    def _cors_origins_must_be_http_urls(cls, value: str) -> str:
        origins = [origin.strip() for origin in value.split(",") if origin.strip()]
        if not origins:
            raise ValueError("CORS_ORIGINS debe incluir al menos un origen")
        for origin in origins:
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"Origen CORS no válido: {origin}")
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
