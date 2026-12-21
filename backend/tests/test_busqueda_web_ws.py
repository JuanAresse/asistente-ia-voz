import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, WebSearchProvider
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider, ResponsesReply
from tests.helpers import DATABASE_URL

CLAVE = "sk-busqueda-secreta-123"
CLAVE_SERVIDOR = "oc_sk-busqueda-servidor-123"


def config_proveedor(**overrides: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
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
    datos.update(overrides)
    return datos


@pytest.fixture
def fake() -> Iterator[FakeProvider]:
    proveedor = FakeProvider()
    yield proveedor
    proveedor.close()


@contextmanager
def cliente_ws(fake: FakeProvider) -> Iterator[TestClient]:
    settings = Settings(
        database_url=DATABASE_URL,
        openai_base_url=fake.base_url,
        openai_api_key=None,
        provider_timeout_seconds=2.0,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


@contextmanager
def cliente_ws_servidor(
    fake: FakeProvider, *, web_search_provider: WebSearchProvider = "opencode"
) -> Iterator[TestClient]:
    settings = Settings(
        database_url=DATABASE_URL,
        openai_base_url=fake.base_url,
        openai_api_key=CLAVE_SERVIDOR,
        provider_timeout_seconds=2.0,
        web_search_provider=web_search_provider,
        opencode_web_search_url=fake.web_search_url,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def iniciar_sesion(
    ws: Any,
    *,
    perfil_id: str | None = None,
    proveedor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": "es",
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": None,
            "proveedor": proveedor if proveedor is not None else config_proveedor(),
        }
    )
    respuesta: dict[str, Any] = ws.receive_json()
    assert respuesta["type"] == "session.ready"
    return respuesta


def iniciar_sesion_sin_proveedor(ws: Any, *, perfil_id: str | None = None) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": "es",
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": None,
            "proveedor": None,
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


def nombres_herramientas(cuerpo: dict[str, Any]) -> list[str]:
    return [herramienta["function"]["name"] for herramienta in cuerpo["tools"]]


def ultimo_resultado_herramienta(fake: FakeProvider) -> dict[str, Any]:
    cuerpo = peticiones_chat(fake)[-1]
    mensaje = next(mensaje for mensaje in reversed(cuerpo["messages"]) if mensaje["role"] == "tool")
    resultado: dict[str, Any] = json.loads(mensaje["content"])
    return resultado


def fuentes_de_prueba() -> list[dict[str, str]]:
    return [
        {"titulo": "Precio del oro hoy", "url": "https://example.com/oro"},
        {"titulo": "Mercado de metales", "url": "https://example.com/mercado"},
    ]


def test_buscar_web_is_offered_uses_responses_api_with_user_key_and_shows_sources(
    fake: FakeProvider, capfd: pytest.CaptureFixture[str]
) -> None:
    fuentes = fuentes_de_prueba()
    fake.responses_replies.append(
        ResponsesReply(texto="El oro sube un 1 % hoy según las fuentes.", fuentes=fuentes)
    )
    replies = [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": "call_buscar",
                    "name": "buscar_web",
                    "arguments": {"consulta": "precio del oro hoy"},
                }
            ],
        ),
        ChatReply(texto="Hoy el oro sube un uno por ciento."),
    ]
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        listo = iniciar_sesion(ws, perfil_id=perfil)
        assert listo["capacidades"]["busqueda_web_nativa"] is True

        eventos = hacer_turno(ws, fake, "¿cuánto cuesta el oro hoy?", replies)

        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "Hoy el oro sube un uno por ciento."
        inicios = actividad(eventos, "start")
        fines = actividad(eventos, "end")
        assert [evento["tool"] for evento in inicios] == ["buscar_web"]
        assert [evento["ok"] for evento in fines] == [True]
        assert inicios[0]["call_id"] == "call_buscar"

        fuentes_evento = next(evento for evento in eventos if evento["type"] == "web.sources")
        assert fuentes_evento["turno_id"] == eventos[0]["turno_id"]
        assert fuentes_evento["call_id"] == "call_buscar"
        assert fuentes_evento["fuentes"] == fuentes
        indice_inicio = next(
            indice
            for indice, evento in enumerate(eventos)
            if evento["type"] == "tool.activity" and evento["phase"] == "start"
        )
        indice_fuentes = eventos.index(fuentes_evento)
        indice_fin = next(
            indice
            for indice, evento in enumerate(eventos)
            if evento["type"] == "tool.activity" and evento["phase"] == "end"
        )
        assert indice_inicio < indice_fuentes < indice_fin

        conversacion_id = eventos[0]["conversacion_id"]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": perfil},
        )
        assert detalle.status_code == 200
        turno = detalle.json()["turnos"][-1]
        assert turno["herramientas"] == [{"nombre": "buscar_web", "ok": True, "fuentes": fuentes}]
        assert CLAVE not in detalle.text

        ajeno = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": str(uuid.uuid4())},
        )
        assert ajeno.status_code == 404
        assert "example.com/oro" not in ajeno.text

    chats = peticiones_chat(fake)
    assert len(chats) == 2
    primer_chat = chats[0]
    assert "buscar_web" in nombres_herramientas(primer_chat)
    assert {
        "hora_fecha",
        "clima",
        "abrir_web",
        "recuerdo",
        "notas",
        "listas",
        "temporizador",
        "recordatorio",
        "buscar_web",
    }.issubset(set(nombres_herramientas(primer_chat)))
    assert all(herramienta["type"] == "function" for herramienta in primer_chat["tools"])
    assert primer_chat["tool_choice"] == "auto"

    resultado = ultimo_resultado_herramienta(fake)
    assert resultado["ok"] is True
    assert resultado["resultado"] == {
        "consulta": "precio del oro hoy",
        "respuesta": "El oro sube un 1 % hoy según las fuentes.",
        "fuentes": fuentes,
    }

    respuestas = fake.peticiones("/v1/responses")
    assert len(respuestas) == 1
    peticion = respuestas[0]
    assert peticion["headers"]["authorization"] == f"Bearer {CLAVE}"
    cuerpo = peticion["json"]
    assert cuerpo["model"] == "gpt-4o-mini"
    assert cuerpo["input"] == "precio del oro hoy"
    assert any(
        isinstance(herramienta, dict) and str(herramienta.get("type", "")).startswith("web_search")
        for herramienta in cuerpo["tools"]
    )
    assert "español" in cuerpo["instructions"]

    serializado = json.dumps(eventos, ensure_ascii=False)
    assert CLAVE not in serializado
    capturado = capfd.readouterr()
    assert CLAVE not in capturado.out
    assert CLAVE not in capturado.err


def test_buscar_web_is_not_offered_when_capability_is_disabled(fake: FakeProvider) -> None:
    proveedor = config_proveedor(usar_busqueda_web_nativa=False)
    replies = [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": "call_buscar",
                    "name": "buscar_web",
                    "arguments": {"consulta": "noticias de hoy"},
                }
            ],
        ),
        ChatReply(texto="No puedo buscar en la web ahora mismo."),
    ]
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        listo = iniciar_sesion(ws, proveedor=proveedor)
        assert listo["capacidades"]["busqueda_web_nativa"] is False

        eventos = hacer_turno(ws, fake, "busca noticias de hoy", replies)

        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "No puedo buscar en la web ahora mismo."
        assert actividad(eventos, "end")[0]["ok"] is False
        assert not [evento for evento in eventos if evento["type"] == "web.sources"]
        resultado = ultimo_resultado_herramienta(fake)
        assert resultado["ok"] is False
        assert resultado["error"]["code"] == "herramienta_desconocida"

    chats = peticiones_chat(fake)
    assert len(chats) == 2
    assert "buscar_web" not in nombres_herramientas(chats[0])
    assert fake.peticiones("/v1/responses") == []


def test_custom_provider_never_offers_buscar_web(fake: FakeProvider) -> None:
    proveedor = config_proveedor(
        preset="custom",
        base_url=fake.base_url,
        usar_busqueda_web_nativa=True,
    )
    replies = [ChatReply(texto="Hola desde un Proveedor personalizado.")]
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        listo = iniciar_sesion(ws, proveedor=proveedor)
        assert listo["capacidades"]["busqueda_web_nativa"] is False

        eventos = hacer_turno(ws, fake, "hola", replies)

        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "Hola desde un Proveedor personalizado."

    chats = peticiones_chat(fake)
    assert len(chats) == 1
    assert "buscar_web" not in nombres_herramientas(chats[0])
    assert fake.peticiones("/v1/responses") == []


@pytest.mark.parametrize(
    ("responses_mode", "codigo"),
    [
        ("500", "proveedor_no_disponible"),
        ("401", "clave_invalida"),
        ("429", "limite_velocidad"),
        ("402", "sin_saldo"),
    ],
)
def test_web_search_error_does_not_break_the_turn(
    fake: FakeProvider,
    responses_mode: str,
    codigo: str,
    capfd: pytest.CaptureFixture[str],
) -> None:
    fake.responses_mode = responses_mode
    replies = [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": "call_buscar",
                    "name": "buscar_web",
                    "arguments": {"consulta": "resultado del partido"},
                }
            ],
        ),
        ChatReply(texto="No he podido consultar la web, pero puedo ayudarte con otra cosa."),
    ]
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        eventos = hacer_turno(ws, fake, "¿cómo quedó el partido?", replies)

        assert eventos[-1]["status"] == "completado"
        assert (
            eventos[-1]["text"]
            == "No he podido consultar la web, pero puedo ayudarte con otra cosa."
        )
        assert [evento["ok"] for evento in actividad(eventos, "end")] == [False]
        assert not [evento for evento in eventos if evento["type"] == "web.sources"]

        resultado = ultimo_resultado_herramienta(fake)
        assert resultado["ok"] is False
        assert resultado["error"]["code"] == codigo
        assert CLAVE not in json.dumps(resultado, ensure_ascii=False)

        conversacion_id = eventos[0]["conversacion_id"]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": perfil},
        )
        assert detalle.status_code == 200
        turno = detalle.json()["turnos"][-1]
        assert turno["estado"] == "completado"
        assert turno["herramientas"] == [{"nombre": "buscar_web", "ok": False, "error": codigo}]
        assert CLAVE not in detalle.text

    respuestas = fake.peticiones("/v1/responses")
    assert len(respuestas) == 1
    assert respuestas[0]["headers"]["authorization"] == f"Bearer {CLAVE}"
    assert CLAVE not in json.dumps(eventos, ensure_ascii=False)
    capturado = capfd.readouterr()
    assert CLAVE not in capturado.out
    assert CLAVE not in capturado.err


def test_empty_web_search_response_returns_structured_tool_error(fake: FakeProvider) -> None:
    fake.responses_replies.append(ResponsesReply(texto="", fuentes=[]))
    replies = [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": "call_buscar",
                    "name": "buscar_web",
                    "arguments": {"consulta": "tema sin resultados"},
                }
            ],
        ),
        ChatReply(texto="La búsqueda no devolvió resultados."),
    ]
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        eventos = hacer_turno(ws, fake, "busca algo inexistente", replies)

        assert eventos[-1]["status"] == "completado"
        assert actividad(eventos, "end")[0]["ok"] is False
        assert not [evento for evento in eventos if evento["type"] == "web.sources"]
        resultado = ultimo_resultado_herramienta(fake)
        assert resultado["error"]["code"] == "respuesta_invalida"


def _replies_con_busqueda() -> list[ChatReply]:
    return [
        ChatReply(
            texto="",
            tool_calls=[
                {
                    "id": "call_buscar",
                    "name": "buscar_web",
                    "arguments": {"consulta": "precio del oro hoy"},
                }
            ],
        ),
        ChatReply(texto="Hoy el oro sube un uno por ciento."),
    ]


def test_server_key_with_opencode_web_search_uses_console_api_and_shows_sources(
    fake: FakeProvider, capfd: pytest.CaptureFixture[str]
) -> None:
    fake.web_search_replies.append(
        [
            {
                "url": "https://example.com/oro",
                "title": "Precio del oro hoy",
                "content": "El oro sube un 1 % hoy según las fuentes.",
            },
            {
                "url": "https://example.com/mercado",
                "title": "Mercado de metales",
                "content": "Cotización actualizada del mercado.",
            },
        ]
    )
    perfil = str(uuid.uuid4())
    with (
        cliente_ws_servidor(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        listo = iniciar_sesion_sin_proveedor(ws, perfil_id=perfil)
        assert listo["clave_origen"] == "servidor"
        assert listo["capacidades"]["busqueda_web_nativa"] is True

        eventos = hacer_turno(ws, fake, "¿cuánto cuesta el oro hoy?", _replies_con_busqueda())

        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "Hoy el oro sube un uno por ciento."
        assert [evento["tool"] for evento in actividad(eventos, "start")] == ["buscar_web"]
        assert [evento["ok"] for evento in actividad(eventos, "end")] == [True]
        fuentes = [
            {"titulo": "Precio del oro hoy", "url": "https://example.com/oro"},
            {"titulo": "Mercado de metales", "url": "https://example.com/mercado"},
        ]
        fuentes_evento = next(evento for evento in eventos if evento["type"] == "web.sources")
        assert fuentes_evento["fuentes"] == fuentes

        resultado = ultimo_resultado_herramienta(fake)
        assert resultado["ok"] is True
        assert resultado["resultado"]["consulta"] == "precio del oro hoy"
        assert resultado["resultado"]["fuentes"] == fuentes
        assert "El oro sube un 1 % hoy" in resultado["resultado"]["respuesta"]
        assert "Cotización actualizada del mercado." in resultado["resultado"]["respuesta"]
        assert CLAVE_SERVIDOR not in json.dumps(eventos, ensure_ascii=False)

        conversacion_id = eventos[0]["conversacion_id"]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": perfil},
        )
        assert detalle.status_code == 200
        turno = detalle.json()["turnos"][-1]
        assert turno["herramientas"] == [{"nombre": "buscar_web", "ok": True, "fuentes": fuentes}]
        assert CLAVE_SERVIDOR not in detalle.text

    assert fake.peticiones("/v1/responses") == []
    busquedas = fake.peticiones("/console/api/websearch")
    assert len(busquedas) == 1
    peticion = busquedas[0]
    assert peticion["headers"]["authorization"] == f"Bearer {CLAVE_SERVIDOR}"
    assert peticion["json"] == {"query": "precio del oro hoy"}
    assert peticion["headers"]["x-opencode-session"].startswith("vox-")
    chats = peticiones_chat(fake)
    assert len(chats) == 2
    assert "buscar_web" in nombres_herramientas(chats[0])
    peticiones_chat_crudas = fake.peticiones("/v1/chat/completions")
    assert peticiones_chat_crudas[0]["headers"]["x-opencode-session"].startswith("vox-")
    capturado = capfd.readouterr()
    assert CLAVE_SERVIDOR not in capturado.out
    assert CLAVE_SERVIDOR not in capturado.err


@pytest.mark.parametrize(
    ("modo", "codigo"),
    [
        ("401", "clave_invalida"),
        ("402", "sin_saldo"),
        ("403", "peticion_invalida"),
        ("429", "limite_velocidad"),
        ("500", "proveedor_no_disponible"),
    ],
)
def test_opencode_web_search_error_does_not_break_the_turn(
    fake: FakeProvider, modo: str, codigo: str
) -> None:
    fake.mode_por_ruta["/console/api/websearch"] = modo
    perfil = str(uuid.uuid4())
    with (
        cliente_ws_servidor(fake) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion_sin_proveedor(ws, perfil_id=perfil)
        eventos = hacer_turno(ws, fake, "¿cómo quedó el partido?", _replies_con_busqueda())

        assert eventos[-1]["status"] == "completado"
        assert [evento["ok"] for evento in actividad(eventos, "end")] == [False]
        assert not [evento for evento in eventos if evento["type"] == "web.sources"]
        resultado = ultimo_resultado_herramienta(fake)
        assert resultado["ok"] is False
        assert resultado["error"]["code"] == codigo
        assert CLAVE_SERVIDOR not in json.dumps(resultado, ensure_ascii=False)

        conversacion_id = eventos[0]["conversacion_id"]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}",
            headers={"X-Vox-Profile": perfil},
        )
        turno = detalle.json()["turnos"][-1]
        assert turno["herramientas"] == [{"nombre": "buscar_web", "ok": False, "error": codigo}]
        assert CLAVE_SERVIDOR not in detalle.text

    assert fake.peticiones("/v1/responses") == []


def test_opencode_web_search_empty_results_returns_structured_tool_error(
    fake: FakeProvider,
) -> None:
    fake.web_search_replies.append([])
    with cliente_ws_servidor(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion_sin_proveedor(ws)
        eventos = hacer_turno(ws, fake, "busca algo inexistente", _replies_con_busqueda())

        assert eventos[-1]["status"] == "completado"
        assert actividad(eventos, "end")[0]["ok"] is False
        assert not [evento for evento in eventos if evento["type"] == "web.sources"]
        resultado = ultimo_resultado_herramienta(fake)
        assert resultado["error"]["code"] == "respuesta_invalida"


def test_server_key_with_web_search_disabled_does_not_offer_buscar_web(
    fake: FakeProvider,
) -> None:
    replies = [ChatReply(texto="No puedo buscar en la web ahora mismo.")]
    with (
        cliente_ws_servidor(fake, web_search_provider="none") as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        listo = iniciar_sesion_sin_proveedor(ws)
        assert listo["clave_origen"] == "servidor"
        assert listo["capacidades"]["busqueda_web_nativa"] is False

        eventos = hacer_turno(ws, fake, "busca noticias de hoy", replies)

        assert eventos[-1]["status"] == "completado"
    chats = peticiones_chat(fake)
    assert len(chats) == 1
    assert "buscar_web" not in nombres_herramientas(chats[0])
    assert fake.peticiones("/console/api/websearch") == []
    assert fake.peticiones("/v1/responses") == []
