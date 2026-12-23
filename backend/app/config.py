from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.providers.config import normalizar_base_url

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
WebSearchProvider = Literal["openai", "opencode", "none"]
OtelProtocolo = Literal["http/protobuf"]
OtelCapturaContenido = Literal["NO_CONTENT"]


class Settings(BaseSettings):
    """Configuración del backend, validada al arrancar desde variables de entorno."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Vox"
    app_version: str = "0.1.0"
    database_url: str = "postgresql+asyncpg://vox:vox@localhost:5432/vox"
    cors_origins: str = "http://localhost:8080,http://localhost:5173"
    log_level: LogLevel = "INFO"

    # Proveedor por defecto. Si hay Clave en el entorno, la app funciona en modo servidor
    # (demo pública: el visitante no introduce ninguna). Sin Clave, se usa BYOK desde la app.
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    default_chat_model: str = "gpt-4o-mini"
    default_stt_model: str = "gpt-4o-mini-transcribe"
    default_tts_model: str = "gpt-4o-mini-tts"
    default_embeddings_model: str = "text-embedding-3-small"
    default_tts_voice_es: str = "nova"
    default_tts_voice_en: str = "alloy"
    provider_timeout_seconds: float = Field(default=20.0, gt=0, le=120)

    # Búsqueda web del modo servidor: "openai" (herramienta nativa de Responses),
    # "opencode" (API HTTP de OpenCode Console) o "none" (desactivada).
    web_search_provider: WebSearchProvider = "openai"
    opencode_web_search_url: str = "https://opencode.ai/console/api/websearch"

    # Open-Meteo para la Herramienta clima (URLs configurables para pruebas con un stub local).
    open_meteo_geocoding_url: str = "https://geocoding-api.open-meteo.com/v1/search"
    open_meteo_forecast_url: str = "https://api.open-meteo.com/v1/forecast"

    # Memoria a largo plazo (Recuerdos): recuperación, deduplicación y embeddings.
    embeddings_dimension: int = Field(default=1536, gt=0, le=8192)
    memory_similarity_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    memory_top_k: int = Field(default=8, gt=0, le=100)
    memory_context_token_budget: int = Field(default=600, gt=0, le=100_000)

    # Planificador de Avisos (un solo proceso): cada cuánto revisa los vencidos.
    avisos_scheduler_interval_seconds: float = Field(default=0.25, gt=0, le=60)

    # Límite de tasa por IP (en memoria, un solo proceso). Un valor de 0 desactiva ese límite.
    rate_limit_window_seconds: float = Field(default=60.0, gt=0, le=3600)
    rate_limit_ws_connections: int = Field(default=60, ge=0, le=100_000)
    rate_limit_turns: int = Field(default=120, ge=0, le=100_000)

    # Trazas OpenTelemetry opt-in (extra [otel]); sin endpoint OTLP son no-op.
    # Privacidad: la captura de contenido GenAI no está implementada; solo NO_CONTENT.
    otel_service_name: str = "vox-backend"
    otel_exporter_otlp_endpoint: str | None = None
    otel_exporter_otlp_traces_endpoint: str | None = None
    otel_exporter_otlp_protocol: OtelProtocolo = "http/protobuf"
    otel_sdk_disabled: bool = False
    otel_instrumentation_genai_capture_content: OtelCapturaContenido = "NO_CONTENT"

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

    @field_validator("openai_base_url")
    @classmethod
    def _openai_base_url_must_be_http_url(cls, value: str) -> str:
        return normalizar_base_url(value)

    @field_validator("open_meteo_geocoding_url", "open_meteo_forecast_url")
    @classmethod
    def _open_meteo_urls_must_be_http_urls(cls, value: str) -> str:
        limpia = value.strip()
        if not limpia.startswith(("http://", "https://")):
            raise ValueError("Las URLs de Open-Meteo deben empezar por http:// o https://")
        return limpia

    @field_validator("opencode_web_search_url")
    @classmethod
    def _opencode_web_search_url_must_be_http_url(cls, value: str) -> str:
        return normalizar_base_url(value)

    @field_validator(
        "otel_exporter_otlp_endpoint", "otel_exporter_otlp_traces_endpoint", mode="before"
    )
    @classmethod
    def _otel_endpoints_must_be_http_urls(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("El endpoint OTLP debe empezar por http:// o https://")
        limpia = value.strip()
        if not limpia:
            return None
        if not limpia.startswith(("http://", "https://")):
            raise ValueError("El endpoint OTLP debe empezar por http:// o https://")
        return limpia

    @field_validator("otel_service_name")
    @classmethod
    def _otel_service_name_must_not_be_empty(cls, value: str) -> str:
        limpio = value.strip()
        if not limpio:
            raise ValueError("OTEL_SERVICE_NAME no puede estar vacío")
        return limpio

    @field_validator("otel_exporter_otlp_protocol", mode="before")
    @classmethod
    def _otel_protocol_must_be_http_protobuf(cls, value: object) -> object:
        if isinstance(value, str):
            normalizado = value.strip().lower()
            if normalizado != "http/protobuf":
                raise ValueError("OTEL_EXPORTER_OTLP_PROTOCOL solo admite http/protobuf")
            return normalizado
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def clave_servidor(self) -> str | None:
        """Clave del servidor para autoalojamiento; None si no hay o está en blanco."""
        if self.openai_api_key is None:
            return None
        value = self.openai_api_key.get_secret_value().strip()
        return value or None


@lru_cache
def get_settings() -> Settings:
    return Settings()
