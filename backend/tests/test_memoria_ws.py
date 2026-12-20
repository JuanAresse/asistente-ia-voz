import json
import logging
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.logging import LOGGER_NAME
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE = "sk-memoria-123"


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
def cliente_ws(fake: FakeProvider, **overrides: Any) -> Iterator[TestClient]:
    opciones: dict[str, Any] = {
        "database_url": DATABASE_URL,
        "openai_base_url": fake.base_url,
        "openai_api_key": None,
        "provider_timeout_seconds": 3.0,
    }
    opciones.update(overrides)
    app = create_app(Settings(**opciones))
    with TestClient(app) as client:
        yield client


def iniciar_sesion(
    ws: Any,
    *,
    perfil_id: str | None = None,
    conversacion_id: str | None = None,
    idioma: str = "es",
    proveedor: dict[str, Any] | None = None,
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": idioma,
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": conversacion_id,
            "proveedor": proveedor or config_proveedor(),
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


def esperar(condicion: Callable[[], bool], descripcion: str, timeout: float = 5.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if condicion():
            return
        time.sleep(0.02)
    raise AssertionError(f"Tiempo agotado esperando: {descripcion}")


def extracciones(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if isinstance(peticion.get("json"), dict)
        and not peticion["json"].get("stream")
        and peticion["json"].get("response_format") is not None
    ]


def peticiones_chat_stream(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if isinstance(peticion.get("json"), dict) and peticion["json"].get("stream")
    ]


def hacer_turno(
    ws: Any,
    fake: FakeProvider,
    transcripcion: str,
    replies: list[ChatReply],
    *,
    esperar_extraccion: bool = True,
) -> list[dict[str, Any]]:
    antes_extracciones = len(extracciones(fake))
    fake.transcriptions.append(transcripcion)
    fake.chat_replies.extend(replies)
    ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
    ws.send_bytes(b"audio-falso")
    eventos = recibir_hasta(ws, "assistant.done")
    if esperar_extraccion and eventos[-1]["status"] in {"completado", "interrumpido"}:
        esperar(
            lambda: len(extracciones(fake)) > antes_extracciones,
            "petición de extracción de Recuerdos",
        )
    return eventos


def cabeceras(perfil_id: str) -> dict[str, str]:
    return {"X-Vox-Profile": perfil_id}


def memorias(client: TestClient, perfil_id: str) -> list[dict[str, Any]]:
    response = client.get("/api/memories", headers=cabeceras(perfil_id))
    assert response.status_code == 200
    cuerpo: list[dict[str, Any]] = response.json()
    return cuerpo


def esperar_memoria(
    client: TestClient,
    perfil_id: str,
    condicion: Callable[[dict[str, Any]], bool],
    descripcion: str = "Recuerdo",
) -> dict[str, Any]:
    encontrado: dict[str, Any] | None = None

    def buscar() -> bool:
        nonlocal encontrado
        for recuerdo in memorias(client, perfil_id):
            if condicion(recuerdo):
                encontrado = recuerdo
                return True
        return False

    esperar(buscar, descripcion)
    assert encontrado is not None
    return encontrado


def guardar_por_extraccion(
    ws: Any,
    client: TestClient,
    fake: FakeProvider,
    perfil_id: str,
    contenido: str,
    *,
    critico: bool | None = None,
) -> dict[str, Any]:
    operacion: dict[str, Any] = {"accion": "guardar", "contenido": contenido}
    if critico is not None:
        operacion["critico"] = critico
    fake.extraction_replies.append({"operaciones": [operacion]})
    hacer_turno(ws, fake, f"charla semilla {uuid.uuid4()}", [ChatReply(texto="Entendido.")])
    return esperar_memoria(
        client,
        perfil_id,
        lambda recuerdo: recuerdo["contenido"] == contenido,
        f"recuerdo guardado: {contenido}",
    )


def test_turn_extracts_memories_in_background_and_uses_them_in_new_conversations(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": "El Usuario se llama Ana"}]}
    )
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        eventos = hacer_turno(
            ws,
            fake,
            "me llamo Ana",
            [ChatReply(texto="Encantado, Ana.")],
        )
        assert eventos[-1]["status"] == "completado"
        recuerdo = esperar_memoria(
            client,
            perfil,
            lambda item: item["contenido"] == "El Usuario se llama Ana",
        )
        assert recuerdo["critico"] is True
        assert recuerdo["origen_turno_id"] == eventos[0]["turno_id"]

    peticiones_extraccion = extracciones(fake)
    assert len(peticiones_extraccion) == 1
    extraccion = peticiones_extraccion[0]
    assert extraccion["headers"]["authorization"] == f"Bearer {CLAVE}"
    cuerpo_extraccion = extraccion["json"]
    assert cuerpo_extraccion.get("stream") is not True
    assert cuerpo_extraccion["response_format"]["type"] == "json_schema"
    assert cuerpo_extraccion["response_format"]["json_schema"]["name"] == "extraccion_recuerdos"
    contenido_extraccion = "\n".join(
        mensaje["content"] for mensaje in cuerpo_extraccion["messages"]
    )
    assert "me llamo Ana" in contenido_extraccion
    assert "Encantado, Ana." in contenido_extraccion

    embeddings = fake.peticiones("/v1/embeddings")
    assert embeddings
    assert any(
        "El Usuario se llama Ana" in (peticion["json"].get("input") or [])
        for peticion in embeddings
    )
    assert embeddings[0]["headers"]["authorization"] == f"Bearer {CLAVE}"
    assert embeddings[0]["json"]["model"] == "text-embedding-3-small"

    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        antes_chats = len(peticiones_chat_stream(fake))
        hacer_turno(ws, fake, "¿Cómo me llamo?", [ChatReply(texto="Te llamas Ana.")])
        chats = peticiones_chat_stream(fake)
        assert len(chats) > antes_chats
        prompt_sistema = chats[antes_chats]["json"]["messages"][0]["content"]
        assert "Recuerdos relevantes del Usuario" in prompt_sistema
        assert "El Usuario se llama Ana" in prompt_sistema


def test_extraction_failure_is_logged_and_does_not_break_the_turn(
    fake: FakeProvider, caplog: pytest.LogCaptureFixture
) -> None:
    logger = logging.getLogger(LOGGER_NAME)
    anterior = logger.propagate
    caplog.set_level(logging.WARNING, logger=LOGGER_NAME)
    try:
        fake.extraction_mode = "500"
        perfil = str(uuid.uuid4())
        with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
            logger.propagate = True
            iniciar_sesion(ws, perfil_id=perfil)
            eventos = hacer_turno(ws, fake, "hola", [ChatReply(texto="Hola, soy Vox.")])
            assert eventos[-1] == {
                "type": "assistant.done",
                "turno_id": eventos[0]["turno_id"],
                "text": "Hola, soy Vox.",
                "status": "completado",
            }
            assert memorias(client, perfil) == []

        esperar(
            lambda: any(
                "memory_extraction_failed" in registro.getMessage() for registro in caplog.records
            ),
            "registro del fallo de extracción",
        )
        mensajes = [
            registro.getMessage()
            for registro in caplog.records
            if "memory_extraction_failed" in registro.getMessage()
        ]
        assert all(CLAVE not in mensaje for mensaje in mensajes)
    finally:
        logger.propagate = anterior


def test_similarity_dedup_updates_existing_memory_instead_of_duplicating(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.embedding_map.update(
        {
            "Vive en Madrid": [1.0, 0.0, 0.0],
            "Reside en Madrid": [0.99, 0.05, 0.0],
            "Trabaja en Valencia": [0.0, 1.0, 0.0],
        }
    )
    with (
        cliente_ws(fake, memory_similarity_threshold=0.9) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws, perfil_id=perfil)
        primero = guardar_por_extraccion(ws, client, fake, perfil, "Vive en Madrid")
        segundo = guardar_por_extraccion(ws, client, fake, perfil, "Reside en Madrid")
        assert segundo["id"] == primero["id"]
        assert segundo["contenido"] == "Reside en Madrid"
        assert len(memorias(client, perfil)) == 1

        fake.extraction_replies.append(
            {
                "operaciones": [
                    {
                        "accion": "actualizar",
                        "id": primero["id"],
                        "contenido": "Trabaja en Valencia",
                    }
                ]
            }
        )
        hacer_turno(ws, fake, "ahora trabajo en Valencia", [ChatReply(texto="Anotado.")])
        assert len(memorias(client, perfil)) == 1
        actualizado = esperar_memoria(
            client,
            perfil,
            lambda recuerdo: recuerdo["contenido"] == "Trabaja en Valencia",
        )
        assert actualizado["id"] == primero["id"]


def test_retrieval_uses_top_k_plus_critical_memories(fake: FakeProvider) -> None:
    perfil = str(uuid.uuid4())
    fake.embedding_map.update(
        {
            "Le gusta el café": [0.95, 0.05, 0.0, 0.0],
            "Trabaja en Madrid": [0.1, 0.9, 0.0, 0.0],
            "Tiene un perro": [0.0, 0.0, 1.0, 0.0],
            "El Usuario se llama Ana": [0.0, 0.0, 0.0, 1.0],
            "¿Qué sabes de mí?": [0.95, 0.8, 0.0, 0.0],
        }
    )
    with (
        cliente_ws(fake, memory_top_k=2) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws, perfil_id=perfil)
        guardar_por_extraccion(ws, client, fake, perfil, "Le gusta el café")
        guardar_por_extraccion(ws, client, fake, perfil, "Trabaja en Madrid")
        guardar_por_extraccion(ws, client, fake, perfil, "Tiene un perro")
        guardar_por_extraccion(ws, client, fake, perfil, "El Usuario se llama Ana")

        antes_chats = len(peticiones_chat_stream(fake))
        hacer_turno(ws, fake, "¿Qué sabes de mí?", [ChatReply(texto="Claro.")])
        chats = peticiones_chat_stream(fake)
        prompt = chats[antes_chats]["json"]["messages"][0]["content"]
        assert "Le gusta el café" in prompt
        assert "Trabaja en Madrid" in prompt
        assert "El Usuario se llama Ana" in prompt
        assert "Tiene un perro" not in prompt
        assert "Recuerdos relevantes del Usuario" in prompt

    consultas_embeddings = [
        peticion["json"]["input"]
        for peticion in fake.peticiones("/v1/embeddings")
        if "¿Qué sabes de mí?" in peticion["json"]["input"]
    ]
    assert consultas_embeddings


def test_retrieval_falls_back_to_recent_memories_with_token_budget_when_embeddings_fail(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    with (
        cliente_ws(fake, memory_context_token_budget=8) as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        iniciar_sesion(ws, perfil_id=perfil)
        guardar_por_extraccion(
            ws, client, fake, perfil, "Trabaja como ingeniera en una empresa grande"
        )
        guardar_por_extraccion(ws, client, fake, perfil, "Vive en Madrid")
        fake.fail_embeddings = True

        antes_chats = len(peticiones_chat_stream(fake))
        hacer_turno(ws, fake, "cuéntame algo", [ChatReply(texto="Hola.")])
        chats = peticiones_chat_stream(fake)
        prompt = chats[antes_chats]["json"]["messages"][0]["content"]
        assert "Vive en Madrid" in prompt
        assert "Trabaja como ingeniera en una empresa grande" not in prompt


def test_recuerdo_tool_saves_and_forgets_at_once_and_confirms_the_user(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        antes_chats = len(peticiones_chat_stream(fake))
        eventos = hacer_turno(
            ws,
            fake,
            "recuerda que soy alérgico a los cacahuetes",
            [
                ChatReply(
                    texto="",
                    tool_calls=[
                        {
                            "id": "call_guardar_recuerdo",
                            "name": "recuerdo",
                            "arguments": {
                                "accion": "guardar",
                                "contenido": "El Usuario es alérgico a los cacahuetes",
                            },
                        }
                    ],
                ),
                ChatReply(texto="Lo recordaré: eres alérgico a los cacahuetes."),
            ],
        )
        assert eventos[-1]["status"] == "completado"
        finalizacion = [
            evento
            for evento in eventos
            if evento["type"] == "tool.activity" and evento["phase"] == "end"
        ]
        assert finalizacion[0]["tool"] == "recuerdo"
        assert finalizacion[0]["ok"] is True
        guardado = esperar_memoria(
            client,
            perfil,
            lambda recuerdo: recuerdo["contenido"] == "El Usuario es alérgico a los cacahuetes",
        )
        assert guardado["critico"] is True
        assert guardado["origen_turno_id"] == eventos[0]["turno_id"]

        chats_guardar = peticiones_chat_stream(fake)[antes_chats:]
        assert len(chats_guardar) == 2
        resultado_herramienta = json.loads(chats_guardar[1]["json"]["messages"][-1]["content"])
        assert resultado_herramienta == {
            "ok": True,
            "resultado": {
                "accion": "guardar",
                "estado": "guardado",
                "contenido": "El Usuario es alérgico a los cacahuetes",
                "mensaje": "Recuerdo guardado.",
            },
        }
        nombres_herramientas = [
            herramienta["function"]["name"] for herramienta in chats_guardar[0]["json"]["tools"]
        ]
        assert "recuerdo" in nombres_herramientas

        antes_chats = len(peticiones_chat_stream(fake))
        eventos = hacer_turno(
            ws,
            fake,
            "olvida que soy alérgico a los cacahuetes",
            [
                ChatReply(
                    texto="",
                    tool_calls=[
                        {
                            "id": "call_olvidar_recuerdo",
                            "name": "recuerdo",
                            "arguments": {
                                "accion": "olvidar",
                                "contenido": "El Usuario es alérgico a los cacahuetes",
                            },
                        }
                    ],
                ),
                ChatReply(texto="Lo he olvidado."),
            ],
        )
        assert eventos[-1]["status"] == "completado"
        chats_olvidar = peticiones_chat_stream(fake)[antes_chats:]
        assert (
            "El Usuario es alérgico a los cacahuetes"
            in (chats_olvidar[0]["json"]["messages"][0]["content"])
        )
        resultado_olvido = json.loads(chats_olvidar[1]["json"]["messages"][-1]["content"])
        assert resultado_olvido["ok"] is True
        assert resultado_olvido["resultado"]["estado"] == "olvidado"
        assert resultado_olvido["resultado"]["mensaje"] == "Recuerdo olvidado."
        assert memorias(client, perfil) == []

        antes_chats = len(peticiones_chat_stream(fake))
        hacer_turno(
            ws,
            fake,
            "¿qué sabes de mí?",
            [
                ChatReply(
                    texto="",
                    tool_calls=[
                        {
                            "id": "call_olvidar_inexistente",
                            "name": "recuerdo",
                            "arguments": {
                                "accion": "olvidar",
                                "contenido": "Le gusta el cine",
                            },
                        }
                    ],
                ),
                ChatReply(texto="No encontré ese recuerdo."),
            ],
        )
        chats_despues = peticiones_chat_stream(fake)[antes_chats:]
        assert (
            "El Usuario es alérgico a los cacahuetes"
            not in (chats_despues[0]["json"]["messages"][0]["content"])
        )
        error_olvido = json.loads(chats_despues[1]["json"]["messages"][-1]["content"])
        assert error_olvido["ok"] is False
        assert error_olvido["error"]["code"] == "recuerdo_no_encontrado"


def test_profiles_are_isolated_and_deleted_memories_stop_influencing_turns(
    fake: FakeProvider,
) -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    with cliente_ws(fake) as client:
        with client.websocket_connect("/ws/conversation") as ws_a:
            iniciar_sesion(ws_a, perfil_id=perfil_a)
            recuerdo_a = guardar_por_extraccion(
                ws_a, client, fake, perfil_a, "El Usuario se llama Ana"
            )
        with client.websocket_connect("/ws/conversation") as ws_b:
            iniciar_sesion(ws_b, perfil_id=perfil_b)
            guardar_por_extraccion(ws_b, client, fake, perfil_b, "Le gusta el té")

        assert [r["contenido"] for r in memorias(client, perfil_a)] == ["El Usuario se llama Ana"]
        assert [r["contenido"] for r in memorias(client, perfil_b)] == ["Le gusta el té"]

        ajeno = client.get(f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_b))
        assert ajeno.status_code == 404
        assert ajeno.json()["error"]["code"] == "recuerdo_no_encontrado"
        borrar_ajeno = client.delete(
            f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_b)
        )
        assert borrar_ajeno.status_code == 404
        assert borrar_ajeno.json()["error"]["code"] == "recuerdo_no_encontrado"
        assert len(memorias(client, perfil_a)) == 1

        with client.websocket_connect("/ws/conversation") as ws_a:
            iniciar_sesion(ws_a, perfil_id=perfil_a)
            antes_chats = len(peticiones_chat_stream(fake))
            hacer_turno(ws_a, fake, "hola", [ChatReply(texto="Hola.")])
            prompt_a = peticiones_chat_stream(fake)[antes_chats]["json"]["messages"][0]["content"]
            assert "El Usuario se llama Ana" in prompt_a
            assert "Le gusta el té" not in prompt_a

        with client.websocket_connect("/ws/conversation") as ws_b:
            iniciar_sesion(ws_b, perfil_id=perfil_b)
            antes_chats = len(peticiones_chat_stream(fake))
            hacer_turno(ws_b, fake, "hola", [ChatReply(texto="Hola.")])
            prompt_b = peticiones_chat_stream(fake)[antes_chats]["json"]["messages"][0]["content"]
            assert "Le gusta el té" in prompt_b
            assert "El Usuario se llama Ana" not in prompt_b

        borrar = client.delete(f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_a))
        assert borrar.status_code == 204
        assert memorias(client, perfil_a) == []

        with client.websocket_connect("/ws/conversation") as ws_a:
            iniciar_sesion(ws_a, perfil_id=perfil_a)
            antes_chats = len(peticiones_chat_stream(fake))
            hacer_turno(ws_a, fake, "¿cómo me llamo?", [ChatReply(texto="No lo sé.")])
            prompt_despues = peticiones_chat_stream(fake)[antes_chats]["json"]["messages"][0][
                "content"
            ]
            assert "El Usuario se llama Ana" not in prompt_despues


def test_patch_memory_reembeds_new_content(fake: FakeProvider) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        recuerdo = guardar_por_extraccion(ws, client, fake, perfil, "Le gusta el café")
        antes_embeddings = len(fake.peticiones("/v1/embeddings"))
        response = client.patch(
            f"/api/memories/{recuerdo['id']}",
            headers=cabeceras(perfil),
            json={
                "contenido": "Le gusta el té verde",
                "proveedor": config_proveedor(),
            },
        )
        assert response.status_code == 200
        assert response.json()["contenido"] == "Le gusta el té verde"
        embeddings = fake.peticiones("/v1/embeddings")[antes_embeddings:]
        assert any(
            "Le gusta el té verde" in (peticion["json"].get("input") or [])
            for peticion in embeddings
        )
        listado = memorias(client, perfil)
        assert [item["contenido"] for item in listado] == ["Le gusta el té verde"]


def test_interrupted_turn_also_triggers_background_extraction(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": "El Usuario se llama Ana"}]}
    )
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        antes_extracciones = len(extracciones(fake))
        fake.transcriptions.append("me llamo Ana")
        fake.chat_replies.append(ChatReply(texto="Uno. Dos. Tres. Cuatro.", retraso=0.1))
        ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
        ws.send_bytes(b"audio-falso")
        eventos: list[dict[str, Any]] = []
        while True:
            evento: dict[str, Any] = ws.receive_json()
            eventos.append(evento)
            if evento["type"] == "assistant.delta":
                break
        ws.send_json({"type": "cancel"})
        while True:
            evento = ws.receive_json()
            eventos.append(evento)
            if evento["type"] == "assistant.done":
                break
        assert evento["status"] == "interrumpido"
        esperar(
            lambda: len(extracciones(fake)) > antes_extracciones,
            "extracción tras Turno interrumpido",
        )
        esperar_memoria(
            client,
            perfil,
            lambda recuerdo: recuerdo["contenido"] == "El Usuario se llama Ana",
            "recuerdo extraído tras interrupción",
        )
    peticion_extraccion = extracciones(fake)[-1]["json"]
    contenido = "\n".join(mensaje["content"] for mensaje in peticion_extraccion["messages"])
    assert "me llamo Ana" in contenido
    assert "Vox: " in contenido
