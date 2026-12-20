import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE = "sk-panel-123"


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


def cabeceras(perfil_id: str) -> dict[str, str]:
    return {"X-Vox-Profile": perfil_id}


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
        openai_api_key=CLAVE,
        provider_timeout_seconds=3.0,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        yield client


def iniciar_sesion(
    ws: Any, *, perfil_id: str, conversacion_id: str | None = None
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id,
            "idioma": "es",
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": conversacion_id,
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
) -> dict[str, Any]:
    fake.extraction_replies.append({"operaciones": [{"accion": "guardar", "contenido": contenido}]})
    hacer_turno(
        ws,
        fake,
        f"charla semilla {uuid.uuid4()}",
        [ChatReply(texto="Entendido.")],
    )
    return esperar_memoria(
        client,
        perfil_id,
        lambda recuerdo: recuerdo["contenido"] == contenido,
        f"recuerdo guardado: {contenido}",
    )


def test_memory_crud_reembeds_and_enforces_profile_isolation(fake: FakeProvider) -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    with cliente_ws(fake) as client:
        with client.websocket_connect("/ws/conversation") as ws_a:
            iniciar_sesion(ws_a, perfil_id=perfil_a)
            recuerdo_a = guardar_por_extraccion(ws_a, client, fake, perfil_a, "Le gusta el café")
        with client.websocket_connect("/ws/conversation") as ws_b:
            iniciar_sesion(ws_b, perfil_id=perfil_b)
            guardar_por_extraccion(ws_b, client, fake, perfil_b, "Vive en Madrid")

        propio = client.get(f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_a))
        assert propio.status_code == 200
        assert propio.json()["contenido"] == "Le gusta el café"

        ajeno = client.get(f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_b))
        assert ajeno.status_code == 404
        assert ajeno.json()["error"]["code"] == "recuerdo_no_encontrado"

        patch_ajeno = client.patch(
            f"/api/memories/{recuerdo_a['id']}",
            headers=cabeceras(perfil_b),
            json={"contenido": "Contenido ajeno"},
        )
        assert patch_ajeno.status_code == 404
        assert patch_ajeno.json()["error"]["code"] == "recuerdo_no_encontrado"

        borrar_ajeno = client.delete(
            f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_b)
        )
        assert borrar_ajeno.status_code == 404
        assert [r["id"] for r in memorias(client, perfil_a)] == [recuerdo_a["id"]]

        # Editar sin enviar Proveedor usa la Clave del servidor y vuelve a embeber el contenido.
        antes_embeddings = len(fake.peticiones("/v1/embeddings"))
        patch = client.patch(
            f"/api/memories/{recuerdo_a['id']}",
            headers=cabeceras(perfil_a),
            json={"contenido": "Le gusta el té verde"},
        )
        assert patch.status_code == 200
        assert patch.json()["contenido"] == "Le gusta el té verde"
        nuevas_embeddings = fake.peticiones("/v1/embeddings")[antes_embeddings:]
        assert any(
            "Le gusta el té verde" in (peticion["json"].get("input") or [])
            for peticion in nuevas_embeddings
        )
        assert [r["contenido"] for r in memorias(client, perfil_a)] == ["Le gusta el té verde"]
        assert memorias(client, perfil_b)[0]["contenido"] == "Vive en Madrid"

        borrar = client.delete(f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_a))
        assert borrar.status_code == 204
        assert memorias(client, perfil_a) == []
        assert (
            client.get(f"/api/memories/{recuerdo_a['id']}", headers=cabeceras(perfil_a)).status_code
            == 404
        )
        assert memorias(client, perfil_b)[0]["contenido"] == "Vive en Madrid"


def test_profile_export_contains_turns_tools_and_memories_and_isolates_profiles(
    fake: FakeProvider,
) -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    with cliente_ws(fake) as client:
        with client.websocket_connect("/ws/conversation") as ws_a:
            iniciar_sesion(ws_a, perfil_id=perfil_a)
            fake.extraction_replies.append(
                {"operaciones": [{"accion": "guardar", "contenido": "El Usuario se llama Ana"}]}
            )
            eventos = hacer_turno(
                ws_a,
                fake,
                "¿qué hora es?",
                [
                    ChatReply(
                        texto="",
                        tool_calls=[{"id": "call_hora", "name": "hora_fecha", "arguments": {}}],
                    ),
                    ChatReply(texto="Son las tantas."),
                ],
            )
            assert eventos[-1]["status"] == "completado"
            esperar_memoria(
                client,
                perfil_a,
                lambda recuerdo: recuerdo["contenido"] == "El Usuario se llama Ana",
            )
        with client.websocket_connect("/ws/conversation") as ws_b:
            iniciar_sesion(ws_b, perfil_id=perfil_b)
            guardar_por_extraccion(ws_b, client, fake, perfil_b, "Le gusta el té")

        export_a = client.get("/api/profile/export", headers=cabeceras(perfil_a))
        assert export_a.status_code == 200
        cuerpo = export_a.json()
        assert cuerpo["perfil"]["id"] == perfil_a
        assert "exportado_en" in cuerpo
        assert cuerpo["notas"] == []
        assert cuerpo["listas"] == []
        assert cuerpo["avisos"] == []
        assert len(cuerpo["conversaciones"]) == 1
        conversacion = cuerpo["conversaciones"][0]
        assert conversacion["titulo"] == "¿qué hora es?"
        assert [turno["orden"] for turno in conversacion["turnos"]] == [1]
        turno = conversacion["turnos"][0]
        assert turno["texto_usuario"] == "¿qué hora es?"
        assert turno["texto_asistente"] == "Son las tantas."
        assert turno["estado"] == "completado"
        assert {"nombre": "hora_fecha", "ok": True} in turno["herramientas"]
        assert [recuerdo["contenido"] for recuerdo in cuerpo["recuerdos"]] == [
            "El Usuario se llama Ana"
        ]

        export_b = client.get("/api/profile/export", headers=cabeceras(perfil_b))
        assert export_b.status_code == 200
        cuerpo_b = export_b.json()
        assert cuerpo_b["perfil"]["id"] == perfil_b
        assert [recuerdo["contenido"] for recuerdo in cuerpo_b["recuerdos"]] == ["Le gusta el té"]
        assert all(
            conversacion["titulo"] != "¿qué hora es?" for conversacion in cuerpo_b["conversaciones"]
        )

        perfil_nuevo = str(uuid.uuid4())
        export_vacio = client.get("/api/profile/export", headers=cabeceras(perfil_nuevo))
        assert export_vacio.status_code == 200
        vacio = export_vacio.json()
        assert vacio["perfil"]["id"] == perfil_nuevo
        assert vacio["conversaciones"] == []
        assert vacio["recuerdos"] == []

        assert client.get("/api/profile/export").status_code == 400


def test_delete_profile_memory_only_affects_its_profile_and_keeps_profile(
    fake: FakeProvider,
) -> None:
    perfil_a = str(uuid.uuid4())
    perfil_b = str(uuid.uuid4())
    with cliente_ws(fake) as client:
        with client.websocket_connect("/ws/conversation") as ws_a:
            iniciar_sesion(ws_a, perfil_id=perfil_a)
            guardar_por_extraccion(ws_a, client, fake, perfil_a, "El Usuario se llama Ana")
        with client.websocket_connect("/ws/conversation") as ws_b:
            iniciar_sesion(ws_b, perfil_id=perfil_b)
            guardar_por_extraccion(ws_b, client, fake, perfil_b, "Le gusta el té")

        perfil_a_antes = client.get("/api/profile", headers=cabeceras(perfil_a)).json()
        perfil_b_antes = client.get("/api/profile", headers=cabeceras(perfil_b)).json()

        borrar = client.delete("/api/profile/memory", headers=cabeceras(perfil_a))
        assert borrar.status_code == 204

        assert client.get("/api/profile", headers=cabeceras(perfil_a)).json() == perfil_a_antes
        assert client.get("/api/conversations", headers=cabeceras(perfil_a)).json() == []
        assert memorias(client, perfil_a) == []
        export_a = client.get("/api/profile/export", headers=cabeceras(perfil_a)).json()
        assert export_a["perfil"]["id"] == perfil_a
        assert export_a["conversaciones"] == []
        assert export_a["recuerdos"] == []

        assert client.get("/api/profile", headers=cabeceras(perfil_b)).json() == perfil_b_antes
        conversaciones_b = client.get("/api/conversations", headers=cabeceras(perfil_b)).json()
        assert len(conversaciones_b) == 1
        detalle_b = client.get(
            f"/api/conversations/{conversaciones_b[0]['id']}", headers=cabeceras(perfil_b)
        ).json()
        assert len(detalle_b["turnos"]) == 1
        assert [r["contenido"] for r in memorias(client, perfil_b)] == ["Le gusta el té"]

        assert client.delete("/api/profile/memory").status_code == 400
