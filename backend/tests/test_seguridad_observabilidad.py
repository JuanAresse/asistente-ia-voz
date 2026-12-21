import asyncio
import json
import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy import text
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.db import create_engine
from app.logging import LOGGER_NAME
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL, UNREACHABLE_DATABASE_URL, app_client

CLAVE_SECRETA = "sk-secreta-observabilidad-9f3a"
TEXTO_CONVERSACION = "contenido-confidencial-de-la-conversacion-7b2c"
ORIGEN_PERMITIDO = "http://localhost:5173"


def config_proveedor(**overrides: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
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
    datos.update(overrides)
    return datos


def cabeceras(perfil_id: str) -> dict[str, str]:
    return {"X-Vox-Profile": perfil_id}


@pytest.fixture
def fake() -> Iterator[FakeProvider]:
    proveedor = FakeProvider()
    yield proveedor
    proveedor.close()


@contextmanager
def cliente_ws(fake: FakeProvider, **overrides: Any) -> Iterator[TestClient]:
    opciones: dict[str, Any] = {
        "database_url": DATABASE_URL,
        "openai_base_url": fake.base_url,
        "openai_api_key": None,
        "provider_timeout_seconds": 2.0,
    }
    opciones.update(overrides)
    app = create_app(Settings(**opciones))
    with TestClient(app) as client:
        yield client


def esperar(condicion: Callable[[], bool], descripcion: str, timeout: float = 5.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if condicion():
            return
        time.sleep(0.02)
    raise AssertionError(f"Tiempo agotado esperando: {descripcion}")


def _escanear_base_de_datos() -> str:
    async def escanear() -> str:
        engine = create_engine(DATABASE_URL)
        try:
            async with engine.connect() as connection:
                resultado_tablas = await connection.execute(
                    text(
                        "SELECT tablename FROM pg_tables "
                        "WHERE schemaname = 'public' ORDER BY tablename"
                    )
                )
                tablas: list[str] = [
                    str(tabla) for tabla in cast(list[object], resultado_tablas.scalars().all())
                ]
                volcado: list[str] = []
                for tabla in tablas:
                    filas = await connection.execute(
                        text(f'SELECT row_to_json(fila)::text FROM "{tabla}" fila')
                    )
                    for fila in cast(list[object], filas.scalars().all()):
                        volcado.append(str(fila))
                return "\n".join(volcado)
        finally:
            await engine.dispose()

    return asyncio.run(escanear())


def _eventos_json(lineas: str) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    for linea in lineas.splitlines():
        limpia = linea.strip()
        if not limpia.startswith("{"):
            continue
        eventos.append(json.loads(limpia))
    return eventos


def test_key_never_appears_in_database_logs_or_error_messages_and_logs_are_json(
    fake: FakeProvider, capfd: pytest.CaptureFixture[str]
) -> None:
    perfil = str(uuid.uuid4())
    respuestas_http: list[str] = []
    eventos_ws: list[dict[str, Any]] = []
    mensajes_log: list[str] = []

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            mensajes_log.append(record.getMessage())

    logger = logging.getLogger(LOGGER_NAME)
    handler = Handler()
    logger.addHandler(handler)
    try:
        with cliente_ws(fake) as client:
            ok = client.post("/api/provider/validate", json=config_proveedor())
            assert ok.status_code == 200
            respuestas_http.append(ok.text)

            fake.mode = "401"
            fallo = client.post("/api/provider/validate", json=config_proveedor())
            assert fallo.status_code == 400
            assert fallo.json()["error"]["code"] == "clave_invalida"
            respuestas_http.append(fallo.text)
            fake.mode = "ok"

            with client.websocket_connect("/ws/conversation") as ws:
                ws.send_json(
                    {
                        "type": "session.init",
                        "perfil_id": perfil,
                        "idioma": "es",
                        "zona_horaria": "Europe/Madrid",
                        "conversacion_id": None,
                        "proveedor": config_proveedor(),
                    }
                )
                assert ws.receive_json()["type"] == "session.ready"

                fake.transcriptions.append(TEXTO_CONVERSACION)
                fake.chat_replies.extend(
                    [
                        ChatReply(
                            texto="",
                            tool_calls=[
                                {
                                    "id": "call_hora",
                                    "name": "hora_fecha",
                                    "arguments": {},
                                }
                            ],
                        ),
                        ChatReply(texto="Son las doce."),
                    ]
                )
                ws.send_json(
                    {"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"}
                )
                ws.send_bytes(b"audio-falso")
                while True:
                    evento = ws.receive_json()
                    eventos_ws.append(evento)
                    if evento["type"] == "assistant.done":
                        break

                fake.mode = "401"
                ws.send_json(
                    {"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"}
                )
                ws.send_bytes(b"audio-falso")
                while True:
                    evento = ws.receive_json()
                    eventos_ws.append(evento)
                    if evento["type"] == "turn.failed":
                        turno_fallido = evento
                        break
                assert turno_fallido["code"] == "clave_invalida"
                fake.mode = "ok"

            # Da tiempo a que termine cualquier tarea en segundo plano antes de capturar logs.
            time.sleep(0.1)
    finally:
        logger.removeHandler(handler)

    capturado = capfd.readouterr()
    logs = capturado.out + "\n" + capturado.err
    salida_json = "\n".join(mensajes_log)
    eventos_log = _eventos_json(salida_json)

    assert CLAVE_SECRETA not in logs
    assert TEXTO_CONVERSACION not in logs
    assert "Incorrect API key provided" not in logs
    assert CLAVE_SECRETA not in salida_json
    assert TEXTO_CONVERSACION not in salida_json
    assert "Incorrect API key provided" not in salida_json
    assert mensajes_log
    for respuesta in respuestas_http:
        assert CLAVE_SECRETA not in respuesta
        assert "Incorrect API key provided" not in respuesta
    for evento in eventos_ws:
        serializado = json.dumps(evento, ensure_ascii=False)
        assert CLAVE_SECRETA not in serializado
        assert "Incorrect API key provided" not in serializado
    assert any(
        evento.get("event") == "request"
        and evento.get("request_id")
        and evento.get("method") == "POST"
        and evento.get("path") == "/api/provider/validate"
        and isinstance(evento.get("duration_ms"), (int, float))
        and evento.get("status") == 400
        and evento.get("error_code") == "clave_invalida"
        for evento in eventos_log
    )
    assert any(
        evento.get("event") == "turn"
        and evento.get("estado") == "completado"
        and evento.get("turno_id")
        and evento.get("connection_id")
        and evento.get("duration_ms") is not None
        and any(
            herramienta.get("nombre") == "hora_fecha" for herramienta in evento.get("tools", [])
        )
        for evento in eventos_log
    )
    assert any(
        evento.get("event") == "turn"
        and evento.get("estado") == "fallido"
        and evento.get("error_code") == "clave_invalida"
        for evento in eventos_log
    )
    assert any(
        evento.get("event") == "tool"
        and evento.get("tool") == "hora_fecha"
        and evento.get("turno_id")
        and evento.get("ok") is True
        for evento in eventos_log
    )
    assert all(isinstance(evento, dict) and "event" in evento for evento in eventos_log)
    assert CLAVE_SECRETA not in _escanear_base_de_datos()
    assert TEXTO_CONVERSACION in _escanear_base_de_datos()


def test_log_event_redacts_sensitive_and_conversation_content() -> None:
    capturados: list[str] = []

    class Handler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            capturados.append(record.getMessage())

    logger = logging.getLogger(LOGGER_NAME)
    handler = Handler()
    logger.addHandler(handler)
    try:
        from app.logging import log_event

        log_event(
            "prueba",
            clave="sk-no-debe-salir",
            authorization="Bearer sk-no-debe-salir",
            access_token="sk-token-no-debe-salir",
            texto_usuario="texto privado",
            contenido="otro texto privado",
            entrada_tokens=11,
            salida_tokens=7,
            total_tokens=18,
        )
    finally:
        logger.removeHandler(handler)

    assert capturados
    datos = json.loads(capturados[-1])
    assert "sk-no-debe-salir" not in capturados[-1]
    assert "sk-token-no-debe-salir" not in capturados[-1]
    assert "texto privado" not in capturados[-1]
    assert datos["clave"] == "***"
    assert datos["authorization"] == "***"
    assert datos["access_token"] == "***"
    assert datos["texto_usuario"]["omitido"] is True
    assert datos["contenido"]["omitido"] is True
    assert datos["entrada_tokens"] == 11
    assert datos["salida_tokens"] == 7
    assert datos["total_tokens"] == 18


async def test_rest_validation_cors_security_headers_and_health_ready_are_strict(
    client: AsyncClient,
) -> None:
    health = await client.get("/api/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": "0.1.0"}
    for header, value in {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "strict-origin-when-cross-origin",
        "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
        "cross-origin-opener-policy": "same-origin",
        "cross-origin-resource-policy": "same-origin",
        "strict-transport-security": "max-age=31536000; includeSubDomains",
    }.items():
        assert health.headers[header] == value
    assert "microphone=(self)" in health.headers["permissions-policy"]
    assert health.headers["x-request-id"]

    echo = await client.get("/api/health", headers={"X-Request-ID": "peticion-123"})
    assert echo.headers["x-request-id"] == "peticion-123"
    invalido = await client.get("/api/health", headers={"X-Request-ID": "mal id <script>"})
    assert invalido.headers["x-request-id"] != "mal id <script>"
    assert len(invalido.headers["x-request-id"]) == 32

    preflight = await client.options(
        "/api/profile",
        headers={
            "Origin": ORIGEN_PERMITIDO,
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "X-Vox-Profile, Content-Type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == ORIGEN_PERMITIDO
    assert "PATCH" in preflight.headers["access-control-allow-methods"]
    assert "PUT" not in preflight.headers["access-control-allow-methods"]
    assert "X-Vox-Profile" in preflight.headers["access-control-allow-headers"]
    assert "*" not in preflight.headers["access-control-allow-headers"]

    ajeno = await client.get("/api/health", headers={"Origin": "https://malicioso.example"})
    assert "access-control-allow-origin" not in ajeno.headers
    preflight_ajeno = await client.options(
        "/api/profile",
        headers={
            "Origin": "https://malicioso.example",
            "Access-Control-Request-Method": "PATCH",
        },
    )
    assert preflight_ajeno.status_code == 400
    assert "access-control-allow-origin" not in preflight_ajeno.headers

    perfil = str(uuid.uuid4())
    recuerdo_id = str(uuid.uuid4())
    extra_memoria = await client.patch(
        f"/api/memories/{recuerdo_id}",
        headers=cabeceras(perfil),
        json={"contenido": "válido", "extra": 1},
    )
    assert extra_memoria.status_code == 422
    assert extra_memoria.json()["error"]["code"] == "peticion_invalida"

    for cuerpo in (
        config_proveedor(extra=1),
        config_proveedor(
            modelos={
                "chat": "gpt-4o-mini",
                "stt": "gpt-4o-mini-transcribe",
                "tts": "gpt-4o-mini-tts",
                "embeddings": "text-embedding-3-small",
                "extra": "x",
            }
        ),
        config_proveedor(
            capacidades_declaradas={"stt": False, "tts": False, "embeddings": False, "x": True}
        ),
        config_proveedor(
            preset="custom",
            base_url="ftp://invalido.example/v1",
        ),
    ):
        invalida = await client.post("/api/provider/validate", json=cuerpo)
        assert invalida.status_code == 422
        assert invalida.json()["error"]["code"] == "peticion_invalida"

    for cuerpo in (
        {"contenido": "nota", "extra": 1},
        {"contenido": ""},
    ):
        invalida = await client.post("/api/notes", headers=cabeceras(perfil), json=cuerpo)
        assert invalida.status_code == 422
        assert invalida.json()["error"]["code"] == "peticion_invalida"


async def test_ready_unavailable_response_has_error_envelope_and_security_headers() -> None:
    async with app_client(UNREACHABLE_DATABASE_URL, raise_app_exceptions=False) as client:
        response = await client.get("/api/ready")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "base_de_datos_no_disponible"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-request-id"]


def test_websocket_origin_and_message_validation_are_strict(fake: FakeProvider) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client:
        with client.websocket_connect(
            "/ws/conversation", headers={"Origin": ORIGEN_PERMITIDO}
        ) as ws:
            ws.send_json(
                {
                    "type": "session.init",
                    "perfil_id": perfil,
                    "idioma": "es",
                    "zona_horaria": "Europe/Madrid",
                    "conversacion_id": None,
                    "proveedor": config_proveedor(),
                }
            )
            assert ws.receive_json()["type"] == "session.ready"

            for mensaje in (
                {
                    "type": "utterance",
                    "mime": "audio/webm",
                    "modo": "pulsar_para_hablar",
                    "extra": 1,
                },
                {"type": "utterance", "mime": "audio/webm", "modo": "otro"},
                {"type": "cancel", "extra": 1},
                {"type": "ping", "extra": 1},
                {"type": "desconocido"},
            ):
                ws.send_json(mensaje)
                error = ws.receive_json()
                assert error["type"] == "error"
                assert error["error"]["code"] == "peticion_invalida"

            ws.send_text("[]")
            assert ws.receive_json()["error"]["code"] == "peticion_invalida"
            ws.send_text("{no es json")
            assert ws.receive_json()["error"]["code"] == "peticion_invalida"

            ws.send_json({"type": "ping"})
            assert ws.receive_json() == {"type": "pong"}

        with client.websocket_connect("/ws/conversation") as ws:
            ws.send_bytes(b"audio-antes-de-init")
            error = ws.receive_json()
            assert error["error"]["code"] == "peticion_invalida"
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()

        for init_invalido in (
            {
                "type": "session.init",
                "perfil_id": perfil,
                "idioma": "es",
                "zona_horaria": "Europe/Madrid",
                "proveedor": config_proveedor(),
                "extra": 1,
            },
            {
                "type": "session.init",
                "perfil_id": perfil,
                "idioma": "es",
                "zona_horaria": "Zona/QueNoExiste",
                "proveedor": config_proveedor(),
            },
            {
                "type": "session.init",
                "perfil_id": perfil,
                "idioma": "fr",
                "zona_horaria": "Europe/Madrid",
                "proveedor": config_proveedor(),
            },
            {
                "type": "session.init",
                "perfil_id": perfil,
                "idioma": "es",
                "zona_horaria": "Europe/Madrid",
                "proveedor": config_proveedor(extra=1),
            },
        ):
            with client.websocket_connect("/ws/conversation") as ws:
                ws.send_json(init_invalido)
                error = ws.receive_json()
                assert error["type"] == "error"
                assert error["error"]["code"] == "peticion_invalida"
                with pytest.raises(WebSocketDisconnect):
                    ws.receive_json()
