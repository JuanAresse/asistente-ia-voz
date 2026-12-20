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
