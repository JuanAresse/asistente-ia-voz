import pytest
from pydantic import ValidationError

from app.config import Settings


def test_settings_accept_valid_defaults() -> None:
    settings = Settings()

    assert settings.app_version == "0.1.0"
    assert settings.log_level == "INFO"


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
