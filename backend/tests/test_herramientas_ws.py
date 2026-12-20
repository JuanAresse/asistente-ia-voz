import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fake_open_meteo import FakeOpenMeteo
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE = "sk-herramientas-123"


def config_proveedor() -> dict[str, Any]:
    return {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE,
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


@pytest.fixture
def fake() -> Iterator[FakeProvider]:
    proveedor = FakeProvider()
    yield proveedor
    proveedor.close()


@pytest.fixture
def open_meteo() -> Iterator[FakeOpenMeteo]:
    stub = FakeOpenMeteo()
    yield stub
    stub.close()


@contextmanager
def cliente_ws(fake: FakeProvider, open_meteo: FakeOpenMeteo) -> Iterator[TestClient]:
    settings = Settings(
        database_url=DATABASE_URL,
        openai_base_url=fake.base_url,
        openai_api_key=None,
        provider_timeout_seconds=2.0,
        open_meteo_geocoding_url=open_meteo.geocoding_url,
        open_meteo_forecast_url=open_meteo.forecast_url,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def iniciar_sesion(
    ws: Any,
    *,
    perfil_id: str | None = None,
    zona_horaria: str = "Europe/Madrid",
    idioma: str = "es",
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": idioma,
            "zona_horaria": zona_horaria,
            "conversacion_id": None,
            "proveedor": config_proveedor(),
        }
    )
    respuesta: dict[str, Any] = ws.receive_json()
    assert respuesta["type"] == "session.ready"
    return respuesta


def recibir_hasta(ws: Any, tipo_final: str) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    while True:
        evento: dict[str, Any] = ws.receive_json()
        eventos.append(evento)
        if evento["type"] == tipo_final:
            return eventos


def hacer_turno(
    ws: Any,
    fake: FakeProvider,
    transcripcion: str,
    replies: list[ChatReply],
) -> list[dict[str, Any]]:
    fake.transcriptions.append(transcripcion)
    fake.chat_replies.extend(replies)
    ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
    ws.send_bytes(b"audio-falso")
    return recibir_hasta(ws, "assistant.done")


def actividad(eventos: list[dict[str, Any]], fase: str) -> list[dict[str, Any]]:
    return [
        evento
        for evento in eventos
        if evento["type"] == "tool.activity" and evento["phase"] == fase
    ]


def peticiones_chat(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion["json"]
        for peticion in fake.peticiones("/v1/chat/completions")
        if peticion["json"].get("stream")
    ]


def ultimo_resultado_herramienta(fake: FakeProvider) -> dict[str, Any]:
    cuerpo = peticiones_chat(fake)[-1]
    mensaje = next(mensaje for mensaje in reversed(cuerpo["messages"]) if mensaje["role"] == "tool")
    resultado: dict[str, Any] = json.loads(mensaje["content"])
    return resultado


def test_hora_fecha_returns_local_time_and_persists_tool_use(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    perfil = str(uuid.uuid4())
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": "call_hora", "name": "hora_fecha", "arguments": {}}],
        ),
        ChatReply(texto="Son las diez y media de la mañana."),
    ]
    antes = datetime.now(UTC).astimezone(ZoneInfo("Europe/Madrid"))
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws, perfil_id=perfil, zona_horaria="Europe/Madrid")
        eventos = hacer_turno(ws, fake, "¿qué hora es?", replies)

        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "Son las diez y media de la mañana."
        inicio = actividad(eventos, "start")
        fin = actividad(eventos, "end")
        assert len(inicio) == 1
        assert inicio[0]["tool"] == "hora_fecha"
        assert inicio[0]["call_id"] == "call_hora"
        assert len(fin) == 1
        assert fin[0]["ok"] is True
        assert fin[0]["tool"] == "hora_fecha"
        assert not [e for e in eventos if e["type"] == "browser.action"]

        turno_id = eventos[0]["turno_id"]
        conversacion_id = eventos[0]["conversacion_id"]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": perfil},
        )
        assert detalle.status_code == 200
        turno = detalle.json()["turnos"][-1]
        assert turno["id"] == turno_id
        assert turno["herramientas"] == [{"nombre": "hora_fecha", "ok": True}]

    chats = peticiones_chat(fake)
    assert len(chats) == 2
    assert chats[0]["tool_choice"] == "auto"
    nombres = [tool["function"]["name"] for tool in chats[0]["tools"]]
    assert nombres == [
        "hora_fecha",
        "clima",
        "abrir_web",
        "recuerdo",
        "notas",
        "listas",
        "temporizador",
        "recordatorio",
        "buscar_web",
    ]
    assert all(tool["type"] == "function" for tool in chats[0]["tools"])

    mensajes = chats[1]["messages"]
    assert mensajes[-2]["role"] == "assistant"
    assert mensajes[-2]["tool_calls"] == [
        {
            "id": "call_hora",
            "type": "function",
            "function": {"name": "hora_fecha", "arguments": "{}"},
        }
    ]
    assert mensajes[-1]["role"] == "tool"
    assert mensajes[-1]["tool_call_id"] == "call_hora"

    despues = datetime.now(UTC).astimezone(ZoneInfo("Europe/Madrid"))
    resultado = ultimo_resultado_herramienta(fake)
    assert resultado["ok"] is True
    datos = resultado["resultado"]
    assert datos["zona_horaria"] == "Europe/Madrid"
    assert datos["utc_offset"] == "+01:00"
    assert datos["hora_con_segundos"].startswith(datos["hora"] + ":")
    momento = datetime.fromisoformat(datos["fecha_hora_iso"])
    assert momento.utcoffset() is not None
    assert antes - timedelta(seconds=2) <= momento <= despues + timedelta(seconds=2)


def test_clima_uses_open_meteo_stub_and_returns_weather(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": "call_clima", "name": "clima", "arguments": {"ciudad": "Madrid"}}],
        ),
        ChatReply(texto="En Madrid hace 14,5 grados y está parcialmente nublado."),
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "¿qué tiempo hace en Madrid?", replies)

    assert eventos[-1]["status"] == "completado"
    assert actividad(eventos, "end")[0]["ok"] is True
    assert open_meteo.requests[0] == {
        "path": "/v1/search",
        "query": {
            "name": "Madrid",
            "count": "1",
            "language": "es",
            "format": "json",
        },
    }
    assert open_meteo.requests[1]["path"] == "/v1/forecast"
    consulta = open_meteo.requests[1]["query"]
    assert float(consulta["latitude"]) == pytest.approx(40.4168)
    assert float(consulta["longitude"]) == pytest.approx(-3.7038)
    assert consulta["current"] == (
        "temperature_2m,apparent_temperature,weather_code,wind_speed_10m"
    )
    assert consulta["timezone"] == "auto"

    resultado = ultimo_resultado_herramienta(fake)
    assert resultado["ok"] is True
    datos = resultado["resultado"]
    assert datos["ciudad"] == "Madrid"
    assert datos["pais"] == "España"
    assert datos["temperatura_c"] == 14.5
    assert datos["sensacion_c"] == 13.2
    assert datos["viento_kmh"] == 8.4
    assert datos["estado"] == "Parcialmente nublado"
    assert datos["codigo_tiempo"] == 2


def test_clima_city_not_found_returns_structured_tool_error(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    replies = [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": "call_clima",
                    "name": "clima",
                    "arguments": {"ciudad": "Ciudad Inexistente"},
                }
            ],
        ),
        ChatReply(texto="No encontré esa ciudad."),
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "¿qué tiempo hace en Ciudad Inexistente?", replies)

    assert eventos[-1]["status"] == "completado"
    assert eventos[-1]["text"] == "No encontré esa ciudad."
    assert actividad(eventos, "end")[0]["ok"] is False
    resultado = ultimo_resultado_herramienta(fake)
    assert resultado["ok"] is False
    assert resultado["error"]["code"] == "ciudad_no_encontrada"
    assert len(open_meteo.requests) == 1


def test_clima_service_down_returns_structured_tool_error(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    open_meteo.mode = "error"
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": "call_clima", "name": "clima", "arguments": {"ciudad": "Madrid"}}],
        ),
        ChatReply(texto="El servicio de clima no está disponible ahora mismo."),
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "¿qué tiempo hace en Madrid?", replies)

    assert eventos[-1]["status"] == "completado"
    assert actividad(eventos, "end")[0]["ok"] is False
    resultado = ultimo_resultado_herramienta(fake)
    assert resultado["ok"] is False
    assert resultado["error"]["code"] == "servicio_no_disponible"


def test_clima_invalid_response_returns_structured_tool_error(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    open_meteo.mode = "invalid"
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": "call_clima", "name": "clima", "arguments": {"ciudad": "Madrid"}}],
        ),
        ChatReply(texto="No pude leer el parte meteorológico."),
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "¿qué tiempo hace en Madrid?", replies)

    assert eventos[-1]["status"] == "completado"
    assert actividad(eventos, "end")[0]["ok"] is False
    assert ultimo_resultado_herramienta(fake)["error"]["code"] == "respuesta_invalida"


def test_abrir_web_emits_browser_action(fake: FakeProvider, open_meteo: FakeOpenMeteo) -> None:
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": "call_abrir", "name": "abrir_web", "arguments": {"url": url}}],
        ),
        ChatReply(texto="Abriendo YouTube."),
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "abre YouTube", replies)

    assert eventos[-1]["status"] == "completado"
    assert eventos[-1]["text"] == "Abriendo YouTube."
    indice_inicio = next(
        indice
        for indice, evento in enumerate(eventos)
        if evento["type"] == "tool.activity" and evento["phase"] == "start"
    )
    indice_accion = next(
        indice for indice, evento in enumerate(eventos) if evento["type"] == "browser.action"
    )
    indice_fin = next(
        indice
        for indice, evento in enumerate(eventos)
        if evento["type"] == "tool.activity" and evento["phase"] == "end"
    )
    assert indice_inicio < indice_accion < indice_fin
    accion = eventos[indice_accion]
    assert accion == {
        "type": "browser.action",
        "turno_id": eventos[0]["turno_id"],
        "call_id": "call_abrir",
        "url": url,
    }
    assert actividad(eventos, "end")[0]["ok"] is True
    resultado = ultimo_resultado_herramienta(fake)
    assert resultado == {
        "ok": True,
        "resultado": {"url": url, "accion": "abrir_pestana"},
    }


def test_tool_validation_errors_do_not_break_the_turn(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    casos: list[tuple[str, str | dict[str, Any], str, bool]] = [
        (
            "abrir_web",
            {"url": "javascript:alert(1)"},
            "url_invalida",
            False,
        ),
        (
            "abrir_web",
            {"url": "https://example.com", "extra": "no permitido"},
            "argumentos_invalidos",
            False,
        ),
        ("abrir_web", "{no es json", "argumentos_invalidos", False),
        ("clima", {}, "argumentos_invalidos", False),
        ("hora_fecha", {"idioma": "en"}, "argumentos_invalidos", False),
        ("no_existe", {}, "herramienta_desconocida", False),
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        for indice, (nombre, argumentos, codigo, esperado_ok) in enumerate(casos):
            replies = [
                ChatReply(
                    texto="",
                    tool_calls=[{"id": f"call_{indice}", "name": nombre, "arguments": argumentos}],
                ),
                ChatReply(texto=f"Respuesta final {indice}."),
            ]
            eventos = hacer_turno(ws, fake, f"prueba {indice}", replies)

            assert eventos[-1]["status"] == "completado"
            assert eventos[-1]["text"] == f"Respuesta final {indice}."
            assert actividad(eventos, "end")[0]["ok"] is esperado_ok
            assert not [e for e in eventos if e["type"] == "browser.action"]
            resultado = ultimo_resultado_herramienta(fake)
            assert resultado["ok"] is esperado_ok
            assert resultado["error"]["code"] == codigo


def test_tool_loop_stops_after_five_iterations_and_requests_final_answer(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": f"call_{indice}", "name": "hora_fecha", "arguments": {}}],
        )
        for indice in range(5)
    ]
    replies.append(ChatReply(texto="He terminado."))
    perfil = str(uuid.uuid4())
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws, perfil_id=perfil)
        eventos = hacer_turno(ws, fake, "consulta repetida", replies)

        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "He terminado."
        assert len(actividad(eventos, "start")) == 5
        assert len(actividad(eventos, "end")) == 5
        assert all(evento["ok"] is True for evento in actividad(eventos, "end"))

        conversacion_id = eventos[0]["conversacion_id"]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": perfil},
        )
        turno = detalle.json()["turnos"][-1]
        assert len(turno["herramientas"]) == 5
        assert all(herramienta["nombre"] == "hora_fecha" for herramienta in turno["herramientas"])

    chats = peticiones_chat(fake)
    assert len(chats) == 6
    assert all("tools" in chat for chat in chats[:5])
    assert "tools" not in chats[5]
    assert "tool_choice" not in chats[5]


def test_tool_loop_returns_fallback_when_provider_insists_after_limit(
    fake: FakeProvider, open_meteo: FakeOpenMeteo
) -> None:
    replies = [
        ChatReply(
            texto="",
            tool_calls=[{"id": f"call_{indice}", "name": "hora_fecha", "arguments": {}}],
        )
        for indice in range(6)
    ]
    with (
        cliente_ws(fake, open_meteo) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "insiste", replies)

    assert eventos[-1]["status"] == "completado"
    assert "No he podido completar la solicitud" in eventos[-1]["text"]
    assert len(actividad(eventos, "start")) == 5
    assert len(actividad(eventos, "end")) == 5
    assert len(peticiones_chat(fake)) == 6
