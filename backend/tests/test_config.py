import pytest
from pydantic import ValidationError

from app.config import Settings


def test_settings_accept_valid_defaults() -> None:
    settings = Settings()

    assert settings.app_version == "0.1.0"
    assert settings.log_level == "INFO"
    assert settings.embeddings_dimension == 1536
    assert settings.memory_similarity_threshold == 0.85
    assert settings.memory_top_k == 8
    assert settings.memory_context_token_budget == 600
    assert settings.avisos_scheduler_interval_seconds == 0.25
    assert settings.rate_limit_window_seconds == 60.0
    assert settings.rate_limit_ws_connections == 60
    assert settings.rate_limit_turns == 120
    assert settings.web_search_provider == "openai"
    assert settings.opencode_web_search_url == "https://opencode.ai/console/api/websearch"


def test_settings_validate_memory_limits() -> None:
    with pytest.raises(ValidationError):
        Settings(memory_similarity_threshold=1.5)
    with pytest.raises(ValidationError):
        Settings(memory_top_k=0)
    with pytest.raises(ValidationError):
        Settings(memory_context_token_budget=0)
    with pytest.raises(ValidationError):
        Settings(embeddings_dimension=0)
    with pytest.raises(ValidationError):
        Settings(avisos_scheduler_interval_seconds=0)
    with pytest.raises(ValidationError):
        Settings(avisos_scheduler_interval_seconds=61)


def test_settings_validate_rate_limits() -> None:
    with pytest.raises(ValidationError):
        Settings(rate_limit_window_seconds=0)
    with pytest.raises(ValidationError):
        Settings(rate_limit_window_seconds=3601)
    with pytest.raises(ValidationError):
        Settings(rate_limit_ws_connections=-1)
    with pytest.raises(ValidationError):
        Settings(rate_limit_turns=-1)
    settings = Settings(
        rate_limit_window_seconds=30,
        rate_limit_ws_connections=0,
        rate_limit_turns=5,
    )
    assert settings.rate_limit_window_seconds == 30
    assert settings.rate_limit_ws_connections == 0
    assert settings.rate_limit_turns == 5


def test_settings_reject_an_unknown_log_level() -> None:
    with pytest.raises(ValidationError):
        Settings(log_level="basura")


def test_settings_reject_a_non_async_postgres_database_url() -> None:
    with pytest.raises(ValidationError):
        Settings(database_url="sqlite:///vox.db")


def test_settings_split_cors_origins() -> None:
    settings = Settings(cors_origins="http://localhost:8080, https://vox.example.com")

    assert settings.cors_origins_list == ["http://localhost:8080", "https://vox.example.com"]


def test_settings_reject_an_origin_without_scheme() -> None:
    with pytest.raises(ValidationError):
        Settings(cors_origins="localhost:8080")


def test_settings_accept_custom_open_meteo_urls() -> None:
    settings = Settings(
        open_meteo_geocoding_url="http://127.0.0.1:9000/v1/search",
        open_meteo_forecast_url="http://127.0.0.1:9000/v1/forecast",
    )

    assert settings.open_meteo_geocoding_url == "http://127.0.0.1:9000/v1/search"
    assert settings.open_meteo_forecast_url == "http://127.0.0.1:9000/v1/forecast"


def test_settings_reject_open_meteo_url_without_http_scheme() -> None:
    with pytest.raises(ValidationError):
        Settings(open_meteo_forecast_url="api.open-meteo.com/v1/forecast")
    with pytest.raises(ValidationError):
        Settings(open_meteo_geocoding_url="ftp://geocoding.example/v1/search")


def test_settings_accept_opencode_web_search_configuration() -> None:
    settings = Settings(
        web_search_provider="opencode",
        opencode_web_search_url="https://opencode.ai/console/api/websearch/",
    )

    assert settings.web_search_provider == "opencode"
    assert settings.opencode_web_search_url == "https://opencode.ai/console/api/websearch"


def test_settings_reject_invalid_web_search_configuration() -> None:
    with pytest.raises(ValidationError):
        Settings.model_validate({"web_search_provider": "otro"})
    with pytest.raises(ValidationError):
        Settings(opencode_web_search_url="opencode.ai/console/api/websearch")
