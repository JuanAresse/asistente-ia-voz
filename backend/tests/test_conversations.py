import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE = "sk-conv-123"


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
    app = create_app(
        Settings(
            database_url=DATABASE_URL,
            openai_base_url=fake.base_url,
            openai_api_key=None,
            provider_timeout_seconds=2.0,
        )
    )
    with TestClient(app) as client:
        yield client


@contextmanager
def sesion(client: TestClient, perfil_id: str, conversacion_id: str | None = None) -> Iterator[Any]:
    with client.websocket_connect("/ws/conversation") as ws:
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
        primera = ws.receive_json()
        if primera["type"] == "error":
            assert primera["error"]["code"] == "conversacion_no_encontrada"
            primera = ws.receive_json()
        assert primera["type"] == "session.ready"
        yield ws


def hacer_turno(
    ws: Any, fake: FakeProvider, texto_usuario: str, texto_asistente: str = "Respuesta."
) -> tuple[str, str]:
    fake.transcriptions.append(texto_usuario)
    fake.chat_replies.append(ChatReply(texto=texto_asistente))
    ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
    ws.send_bytes(b"audio-falso")
    eventos: list[dict[str, Any]] = []
    while True:
        evento = ws.receive_json()
        eventos.append(evento)
        if evento["type"] == "assistant.done":
            break
    assert eventos[-1]["status"] == "completado"
    return eventos[0]["conversacion_id"], eventos[0]["turno_id"]


def test_conversation_crud_and_profile_isolation(fake: FakeProvider) -> None:
    with cliente_ws(fake) as client:
        perfil_a, perfil_b = str(uuid.uuid4()), str(uuid.uuid4())
        with sesion(client, perfil_a) as ws:
            conv_a, _ = hacer_turno(ws, fake, "hola desde A", "Hola A.")
            hacer_turno(ws, fake, "segundo turno A", "Segundo A.")
        with sesion(client, perfil_b) as ws:
            conv_b, _ = hacer_turno(ws, fake, "hola desde B", "Hola B.")

        listado = client.get("/api/conversations", headers=cabeceras(perfil_a))
        assert listado.status_code == 200
        assert [c["id"] for c in listado.json()] == [conv_a]
        assert listado.json()[0]["titulo"] == "hola desde A"

        detalle = client.get(f"/api/conversations/{conv_a}", headers=cabeceras(perfil_a))
        assert detalle.status_code == 200
        cuerpo = detalle.json()
        assert cuerpo["titulo"] == "hola desde A"
        assert [t["orden"] for t in cuerpo["turnos"]] == [1, 2]
        assert [
            (t["texto_usuario"], t["texto_asistente"], t["estado"]) for t in cuerpo["turnos"]
        ] == [
            ("hola desde A", "Hola A.", "completado"),
            ("segundo turno A", "Segundo A.", "completado"),
        ]

        ajeno = client.get(f"/api/conversations/{conv_b}", headers=cabeceras(perfil_a))
        assert ajeno.status_code == 404
        borrar_ajeno = client.delete(f"/api/conversations/{conv_b}", headers=cabeceras(perfil_a))
        assert borrar_ajeno.status_code == 404
        assert borrar_ajeno.json()["error"]["code"] == "conversacion_no_encontrada"
        assert (
            client.get(f"/api/conversations/{conv_b}", headers=cabeceras(perfil_b)).status_code
            == 200
        )

        assert client.get("/api/conversations").status_code == 400

        borrar = client.delete(f"/api/conversations/{conv_a}", headers=cabeceras(perfil_a))
        assert borrar.status_code == 204
        assert client.get("/api/conversations", headers=cabeceras(perfil_a)).json() == []
        assert (
            client.get(f"/api/conversations/{conv_a}", headers=cabeceras(perfil_a)).status_code
            == 404
        )


def test_resuming_a_conversation_appends_turns_and_moves_it_to_the_top(
    fake: FakeProvider,
) -> None:
    with cliente_ws(fake) as client:
        perfil = str(uuid.uuid4())
        with sesion(client, perfil) as ws:
            conv1, _ = hacer_turno(ws, fake, "primera charla", "Respuesta uno.")
        time.sleep(0.02)
        with sesion(client, perfil) as ws:
            conv2, _ = hacer_turno(ws, fake, "segunda charla", "Respuesta dos.")

        lista = client.get("/api/conversations", headers=cabeceras(perfil)).json()
        assert [c["id"] for c in lista] == [conv2, conv1]

        time.sleep(0.02)
        with sesion(client, perfil, conversacion_id=conv1) as ws:
            retomada, _ = hacer_turno(ws, fake, "sigo aquí", "Claro.")
            assert retomada == conv1

        lista = client.get("/api/conversations", headers=cabeceras(perfil)).json()
        assert [c["id"] for c in lista] == [conv1, conv2]
        detalle = client.get(f"/api/conversations/{conv1}", headers=cabeceras(perfil)).json()
        assert [t["texto_usuario"] for t in detalle["turnos"]] == [
            "primera charla",
            "sigo aquí",
        ]

    chats = [
        peticion["json"]
        for peticion in fake.peticiones("/v1/chat/completions")
        if peticion["json"].get("stream")
    ]
    mensajes = chats[-1]["messages"]
    assert [(m["role"], m["content"]) for m in mensajes[1:]] == [
        ("user", "primera charla"),
        ("assistant", "Respuesta uno."),
        ("user", "sigo aquí"),
    ]


def test_rolling_summary_is_generated_for_old_turns_and_injected(fake: FakeProvider) -> None:
    with cliente_ws(fake) as client:
        perfil = str(uuid.uuid4())
        with sesion(client, perfil) as ws:
            for numero in range(1, 15):
                if numero == 14:
                    fake.completion_replies.append(
                        "Resumen rodante: el Usuario trató temas iniciales."
                    )
                hacer_turno(ws, fake, f"tema {numero}", f"Respuesta {numero}.")

    peticiones = [peticion["json"] for peticion in fake.peticiones("/v1/chat/completions")]
    chats = [cuerpo for cuerpo in peticiones if cuerpo.get("stream")]
    resumenes = [
        cuerpo
        for cuerpo in peticiones
        if not cuerpo.get("stream") and cuerpo.get("response_format") is None
    ]
    assert len(chats) == 14
    assert len(resumenes) == 1
    assert "tema 1" in resumenes[0]["messages"][1]["content"]
    assert "Resumen previo" not in resumenes[0]["messages"][1]["content"]
    assert "máximo 120 palabras" in resumenes[0]["messages"][0]["content"]

    mensajes13 = chats[12]["messages"]
    assert len(mensajes13) == 1 + 24 + 1
    assert "Resumen de la conversación" not in mensajes13[0]["content"]
    assert mensajes13[1] == {"role": "user", "content": "tema 1"}

    mensajes14 = chats[13]["messages"]
    assert "Resumen de la conversación hasta ahora" in mensajes14[0]["content"]
    assert "Resumen rodante: el Usuario trató temas iniciales." in mensajes14[0]["content"]
    assert len(mensajes14) == 1 + 24 + 1
    assert mensajes14[1] == {"role": "user", "content": "tema 2"}
    assert mensajes14[-1] == {"role": "user", "content": "tema 14"}
