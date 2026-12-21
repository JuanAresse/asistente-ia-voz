import json
from collections.abc import Iterator
from typing import Any

import pytest

from tests.fake_provider import FakeProvider
from tests.helpers import UNREACHABLE_DATABASE_URL, app_client

CLAVE_SECRETA = "sk-test-secreta-123"
OPENAI_BASE_URL = "https://api.openai.com/v1"


@pytest.fixture
def fake_provider() -> Iterator[FakeProvider]:
    provider = FakeProvider()
    yield provider
    provider.close()


def config_payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE_SECRETA,
        "modelos": {
            "chat": "gpt-4o-mini",
            "stt": "gpt-4o-mini-transcribe",
            "tts": "gpt-4o-mini-tts",
            "embeddings": "text-embedding-3-small",
        },
        "voces": {"es": "nova", "en": "alloy"},
        "usar_busqueda_web_nativa": True,
        "capacidades_declaradas": {"stt": False, "tts": False, "embeddings": False},
    }
    data.update(overrides)
    return data


def provider_app(fake: FakeProvider, **overrides: Any) -> Any:
    opciones: dict[str, Any] = {
        "openai_base_url": fake.base_url,
        "provider_timeout_seconds": 0.3,
    }
    opciones.update(overrides)
    return app_client(UNREACHABLE_DATABASE_URL, **opciones)


async def test_validate_openai_key_returns_capabilities_and_calls_the_provider(
    fake_provider: FakeProvider,
) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post("/api/provider/validate", json=config_payload())

    assert response.status_code == 200
    assert response.json() == {
        "valida": True,
        "capacidades": {
            "chat": True,
            "stt": True,
            "tts": True,
            "embeddings": True,
            "busqueda_web_nativa": True,
        },
    }
    assert len(fake_provider.requests) == 1
    request = fake_provider.requests[0]
    assert request["path"] == "/v1/chat/completions"
    assert request["headers"]["authorization"] == f"Bearer {CLAVE_SECRETA}"
    body = json.loads(request["body"])
    assert body["model"] == "gpt-4o-mini"


async def test_validate_openai_with_search_disabled_reports_it(fake_provider: FakeProvider) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post(
            "/api/provider/validate", json=config_payload(usar_busqueda_web_nativa=False)
        )

    assert response.status_code == 200
    assert response.json()["capacidades"]["busqueda_web_nativa"] is False


async def test_validate_custom_provider_never_reports_native_web_search(
    fake_provider: FakeProvider,
) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post(
            "/api/provider/validate",
            json=config_payload(preset="custom", base_url=fake_provider.base_url),
        )

    assert response.status_code == 200
    assert response.json()["capacidades"] == {
        "chat": True,
        "stt": False,
        "tts": False,
        "embeddings": False,
        "busqueda_web_nativa": False,
    }


async def test_validate_custom_provider_reports_only_the_declared_capabilities(
    fake_provider: FakeProvider,
) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post(
            "/api/provider/validate",
            json=config_payload(
                preset="custom",
                base_url=fake_provider.base_url,
                capacidades_declaradas={"stt": True, "tts": True, "embeddings": False},
            ),
        )

    assert response.status_code == 200
    assert response.json()["capacidades"] == {
        "chat": True,
        "stt": True,
        "tts": True,
        "embeddings": False,
        "busqueda_web_nativa": False,
    }


@pytest.mark.parametrize(
    ("mode", "expected_code"),
    [
        ("401", "clave_invalida"),
        ("402", "sin_saldo"),
        ("403", "peticion_invalida"),
        ("429", "limite_velocidad"),
        ("insufficient_quota", "sin_saldo"),
        ("500", "proveedor_no_disponible"),
        ("timeout", "tiempo_agotado"),
    ],
)
async def test_validate_maps_provider_failures_to_stable_codes(
    fake_provider: FakeProvider, mode: str, expected_code: str
) -> None:
    fake_provider.mode = mode
    fake_provider.delay_seconds = 1.0 if mode == "timeout" else 0.0

    async with provider_app(fake_provider) as client:
        response = await client.post("/api/provider/validate", json=config_payload())

    assert response.status_code == 400
    assert response.json()["error"]["code"] == expected_code
    assert CLAVE_SECRETA not in response.text


async def test_validate_rate_limit_reports_the_indicated_wait_without_exposing_details(
    fake_provider: FakeProvider,
) -> None:
    fake_provider.mode = "429"
    async with provider_app(fake_provider) as client:
        response = await client.post("/api/provider/validate", json=config_payload())

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "limite_velocidad"
    assert body["error"]["retry_after"] == 7
    assert "7 segundos" in body["error"]["message"]
    assert CLAVE_SECRETA not in response.text
    assert "Rate limit reached" not in response.text


async def test_validate_requires_a_non_empty_key(fake_provider: FakeProvider) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post("/api/provider/validate", json=config_payload(clave="   "))

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "peticion_invalida"
    assert fake_provider.requests == []


async def test_validate_requires_base_url_for_custom_providers(fake_provider: FakeProvider) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post(
            "/api/provider/validate", json=config_payload(preset="custom", base_url=None)
        )

    assert response.status_code == 422
    assert fake_provider.requests == []


async def test_validate_never_writes_the_key_to_logs_or_responses(
    fake_provider: FakeProvider, capfd: pytest.CaptureFixture[str]
) -> None:
    fake_provider.mode = "ok"
    async with provider_app(fake_provider) as client:
        ok_response = await client.post("/api/provider/validate", json=config_payload())
    fake_provider.mode = "401"
    async with provider_app(fake_provider) as client:
        failed_response = await client.post("/api/provider/validate", json=config_payload())

    captured = capfd.readouterr()
    assert ok_response.status_code == 200
    assert failed_response.status_code == 400
    assert CLAVE_SECRETA not in captured.out
    assert CLAVE_SECRETA not in captured.err
    assert CLAVE_SECRETA not in ok_response.text
    assert CLAVE_SECRETA not in failed_response.text


async def test_provider_defaults_use_client_key_when_the_server_has_none(
    fake_provider: FakeProvider,
) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.get("/api/provider/defaults")

    assert response.status_code == 200
    assert response.json() == {
        "clave_origen": "cliente",
        "preset": "openai",
        "base_url": fake_provider.base_url,
        "modelos": {
            "chat": "gpt-4o-mini",
            "stt": "gpt-4o-mini-transcribe",
            "tts": "gpt-4o-mini-tts",
            "embeddings": "text-embedding-3-small",
        },
        "voces": {"es": "nova", "en": "alloy"},
        "usar_busqueda_web_nativa": True,
    }


async def test_provider_defaults_report_server_key_without_exposing_it(
    fake_provider: FakeProvider,
) -> None:
    server_key = "sk-servidor-secreta-999"
    async with app_client(
        UNREACHABLE_DATABASE_URL, openai_base_url=fake_provider.base_url, openai_api_key=server_key
    ) as client:
        response = await client.get("/api/provider/defaults")

    assert response.status_code == 200
    assert response.json()["clave_origen"] == "servidor"
    assert response.json()["usar_busqueda_web_nativa"] is True
    assert server_key not in response.text


async def test_provider_defaults_disable_web_search_when_server_search_is_none(
    fake_provider: FakeProvider,
) -> None:
    async with app_client(
        UNREACHABLE_DATABASE_URL,
        openai_base_url=fake_provider.base_url,
        openai_api_key="oc_sk-servidor",
        web_search_provider="none",
    ) as client:
        response = await client.get("/api/provider/defaults")

    assert response.status_code == 200
    assert response.json()["clave_origen"] == "servidor"
    assert response.json()["usar_busqueda_web_nativa"] is False


async def test_provider_defaults_expose_opencode_search_and_models_without_the_key(
    fake_provider: FakeProvider,
) -> None:
    server_key = "oc_sk-servidor-secreta-999"
    async with app_client(
        UNREACHABLE_DATABASE_URL,
        openai_base_url=fake_provider.base_url,
        openai_api_key=server_key,
        default_chat_model="deepseek-v4.1-flash",
        default_stt_model="whisper-large-v3-turbo",
        default_tts_model="kokoro-82m",
        default_embeddings_model="text-embedding-3-small",
        default_tts_voice_es="ef_dora",
        default_tts_voice_en="af_heart",
        web_search_provider="opencode",
        opencode_web_search_url=fake_provider.web_search_url,
    ) as client:
        response = await client.get("/api/provider/defaults")

    assert response.status_code == 200
    data = response.json()
    assert data["clave_origen"] == "servidor"
    assert data["usar_busqueda_web_nativa"] is True
    assert data["modelos"] == {
        "chat": "deepseek-v4.1-flash",
        "stt": "whisper-large-v3-turbo",
        "tts": "kokoro-82m",
        "embeddings": "text-embedding-3-small",
    }
    assert data["voces"] == {"es": "ef_dora", "en": "af_heart"}
    assert server_key not in response.text


async def test_validate_is_rejected_when_the_server_has_its_own_key(
    fake_provider: FakeProvider,
) -> None:
    async with app_client(
        UNREACHABLE_DATABASE_URL,
        openai_base_url=fake_provider.base_url,
        openai_api_key="oc_sk-servidor",
    ) as client:
        response = await client.post("/api/provider/validate", json=config_payload())

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "peticion_invalida"
    assert fake_provider.requests == []


async def test_default_openai_base_url_is_used_when_the_server_does_not_override_it(
    fake_provider: FakeProvider,
) -> None:
    async with app_client(UNREACHABLE_DATABASE_URL, openai_api_key=None) as client:
        response = await client.get("/api/provider/defaults")

    assert response.status_code == 200
    assert response.json()["base_url"] == OPENAI_BASE_URL


async def test_validate_can_use_a_custom_base_url_against_the_fake_provider(
    fake_provider: FakeProvider,
) -> None:
    async with provider_app(fake_provider) as client:
        response = await client.post(
            "/api/provider/validate",
            json=config_payload(preset="custom", base_url=f"{fake_provider.base_url}/"),
        )

    assert response.status_code == 200
    assert fake_provider.requests[0]["path"] == "/v1/chat/completions"
