import base64
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE_WS = "sk-ws-secreta-789"
_POR_DEFECTO: Any = object()


def config_proveedor() -> dict[str, Any]:
    return {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE_WS,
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


def iniciar_sesion(
    ws: Any,
    *,
    perfil_id: str | None = None,
    idioma: str = "es",
    zona_horaria: str = "Europe/Madrid",
    conversacion_id: str | None = None,
    proveedor: Any = _POR_DEFECTO,
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": idioma,
            "zona_horaria": zona_horaria,
            "conversacion_id": conversacion_id,
            "proveedor": config_proveedor() if proveedor is _POR_DEFECTO else proveedor,
        }
    )
    respuesta: dict[str, Any] = ws.receive_json()
    return respuesta


def enviar_audio(ws: Any, audio: bytes = b"audio-falso", mime: str = "audio/webm") -> None:
    ws.send_json({"type": "utterance", "mime": mime, "modo": "pulsar_para_hablar"})
    ws.send_bytes(audio)


def recibir_hasta(ws: Any, tipo_final: str) -> list[dict[str, Any]]:
    eventos: list[dict[str, Any]] = []
    while True:
        evento: dict[str, Any] = ws.receive_json()
        eventos.append(evento)
        if evento["type"] == tipo_final:
            return eventos


def peticiones_chat_stream(fake: FakeProvider) -> list[dict[str, Any]]:
    return [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if peticion["json"].get("stream")
    ]


def test_session_without_key_is_rejected(fake: FakeProvider) -> None:
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        respuesta = iniciar_sesion(ws, proveedor=None)

        assert respuesta["type"] == "error"
        assert respuesta["error"]["code"] == "clave_requerida"


def test_origin_not_allowed_is_rejected(fake: FakeProvider) -> None:
    with (
        cliente_ws(fake) as client,
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect(
            "/ws/conversation", headers={"origin": "https://malicioso.example"}
        ),
    ):
        pass


def test_push_to_talk_turn_streams_text_and_audio_and_persists(fake: FakeProvider) -> None:
    fake.transcriptions.append("hola vox")
    fake.chat_replies.append(ChatReply(texto="Hola, soy Vox. ¿En qué puedo ayudarte?"))

    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        ready = iniciar_sesion(ws)
        assert ready["type"] == "session.ready"
        assert ready["clave_origen"] == "cliente"
        assert ready["capacidades"]["tts"] is True

        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")

        tipos = [evento["type"] for evento in eventos]
        assert tipos[0] == "turn.accepted"
        assert tipos[1] == "transcript.user"
        assert tipos[-1] == "assistant.done"
        assert eventos[1]["text"] == "hola vox"
        assert eventos[-1]["status"] == "completado"
        assert eventos[-1]["text"] == "Hola, soy Vox. ¿En qué puedo ayudarte?"
        deltas = "".join(e["delta"] for e in eventos if e["type"] == "assistant.delta")
        assert deltas == "Hola, soy Vox. ¿En qué puedo ayudarte?"
        audios = [e for e in eventos if e["type"] == "assistant.audio"]
        assert [a["seq"] for a in audios] == [0, 1]
        assert all(a["mime"] == "audio/wav" for a in audios)
        assert all(len(base64.b64decode(a["audio_b64"])) > 100 for a in audios)
        conversacion_id = eventos[0]["conversacion_id"]
        turno_id = eventos[0]["turno_id"]

        transcripciones = fake.peticiones("/v1/audio/transcriptions")
        assert len(transcripciones) == 1
        assert transcripciones[0]["headers"]["authorization"] == f"Bearer {CLAVE_WS}"
        chats = peticiones_chat_stream(fake)
        assert len(chats) == 1
        cuerpo_chat = chats[0]["json"]
        assert cuerpo_chat["stream"] is True
        assert cuerpo_chat["model"] == "gpt-4o-mini"
        assert [m["role"] for m in cuerpo_chat["messages"]] == ["system", "user"]
        assert cuerpo_chat["messages"][-1]["content"] == "hola vox"
        assert "español" in cuerpo_chat["messages"][0]["content"]
        speech = fake.peticiones("/v1/audio/speech")
        assert [s["json"]["input"] for s in speech] == ["Hola, soy Vox.", "¿En qué puedo ayudarte?"]
        assert all(s["json"]["voice"] == "nova" for s in speech)

        fake.transcriptions.append("¿qué tal?")
        fake.chat_replies.append(ChatReply(texto="Todo bien."))
        enviar_audio(ws)
        eventos2 = recibir_hasta(ws, "assistant.done")

        assert eventos2[0]["conversacion_id"] == conversacion_id
        assert eventos2[0]["turno_id"] != turno_id
        assert eventos2[-1]["status"] == "completado"
        mensajes2 = peticiones_chat_stream(fake)[1]["json"]["messages"]
        assert [(m["role"], m["content"]) for m in mensajes2[1:]] == [
            ("user", "hola vox"),
            ("assistant", "Hola, soy Vox. ¿En qué puedo ayudarte?"),
            ("user", "¿qué tal?"),
        ]


def test_english_conversation_uses_english_prompt_and_voice(fake: FakeProvider) -> None:
    fake.transcriptions.append("hello there")
    fake.chat_replies.append(ChatReply(texto="Hi, I am Vox."))
    perfil_id = str(uuid.uuid4())

    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil_id, idioma="en", zona_horaria="America/New_York")
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"

        perfil = client.get("/api/profile", headers={"X-Vox-Profile": perfil_id})
        assert perfil.status_code == 200
        assert perfil.json()["idioma_preferido"] == "en"

    chat = peticiones_chat_stream(fake)[0]["json"]
    assert "Reply in English" in chat["messages"][0]["content"]
    assert "America/New_York" in chat["messages"][0]["content"]
    speech = fake.peticiones("/v1/audio/speech")[0]["json"]
    assert speech["voice"] == "alloy"
    cuerpo_stt = fake.peticiones("/v1/audio/transcriptions")[0]["body"]
    assert 'name="language"' in cuerpo_stt
    assert "\r\n\r\nen\r\n" in cuerpo_stt or 'name="language"\r\n\r\nen' in cuerpo_stt


def test_server_key_is_used_when_configured(fake: FakeProvider) -> None:
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))

    with (
        cliente_ws(fake, openai_api_key="sk-servidor-ws") as client,
        client.websocket_connect("/ws/conversation") as ws,
    ):
        ready = iniciar_sesion(ws, proveedor=None)
        assert ready["clave_origen"] == "servidor"
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"

    assert peticiones_chat_stream(fake)[0]["headers"]["authorization"] == ("Bearer sk-servidor-ws")


def test_provider_failure_emits_turn_failed_and_next_turn_works(fake: FakeProvider) -> None:
    fake.mode = "401"
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        aceptado = ws.receive_json()
        assert aceptado["type"] == "turn.accepted"
        fallo = ws.receive_json()
        assert fallo == {
            "type": "turn.failed",
            "turno_id": aceptado["turno_id"],
            "code": "clave_invalida",
        }

        fake.mode = "ok"
        fake.transcriptions.append("hola")
        fake.chat_replies.append(ChatReply(texto="De vuelta."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")

        assert eventos[0]["conversacion_id"] == aceptado["conversacion_id"]
        assert eventos[-1]["status"] == "completado"


def test_empty_transcription_fails_with_sin_voz_and_is_not_used_as_context(
    fake: FakeProvider,
) -> None:
    fake.transcriptions.append("   ")
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        aceptado = ws.receive_json()
        fallo = ws.receive_json()
        assert aceptado["type"] == "turn.accepted"
        assert fallo["type"] == "turn.failed"
        assert fallo["code"] == "sin_voz"

        fake.transcriptions.append("hola")
        fake.chat_replies.append(ChatReply(texto="Hola."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"

    mensajes = peticiones_chat_stream(fake)[0]["json"]["messages"]
    assert [(m["role"], m["content"]) for m in mensajes[1:]] == [("user", "hola")]


def test_cancel_interrupts_the_turn_and_keeps_partial_text(fake: FakeProvider) -> None:
    texto_largo = "Uno. Dos. Tres. Cuatro."
    fake.transcriptions.extend(["cuéntame algo", "sigue"])
    fake.chat_replies.extend([ChatReply(texto=texto_largo, retraso=0.1), ChatReply(texto="Vale.")])

    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos: list[dict[str, Any]] = []
        while True:
            evento = ws.receive_json()
            eventos.append(evento)
            if evento["type"] == "assistant.delta":
                break
        ws.send_json({"type": "cancel", "turno_id": eventos[0]["turno_id"]})
        while True:
            evento = ws.receive_json()
            eventos.append(evento)
            if evento["type"] == "assistant.done":
                break

        assert evento["status"] == "interrumpido"
        assert 0 < len(evento["text"]) < len(texto_largo)

        enviar_audio(ws)
        eventos2 = recibir_hasta(ws, "assistant.done")
        assert eventos2[-1]["status"] == "completado"

    mensajes2 = peticiones_chat_stream(fake)[1]["json"]["messages"]
    asistente = [m["content"] for m in mensajes2 if m["role"] == "assistant"]
    assert asistente == [evento["text"]]


def test_cancel_during_speech_synthesis_interrupts_the_turn(fake: FakeProvider) -> None:
    fake.transcriptions.append("cuéntame algo")
    fake.chat_replies.append(ChatReply(texto="Primera frase. Segunda frase."))
    fake.speech_delay_seconds = 0.6

    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos: list[dict[str, Any]] = []
        while True:
            evento = ws.receive_json()
            eventos.append(evento)
            if evento["type"] == "assistant.delta":
                break
        limite = time.monotonic() + 2.0
        while not fake.peticiones("/v1/audio/speech") and time.monotonic() < limite:
            time.sleep(0.02)
        assert fake.peticiones("/v1/audio/speech"), "la síntesis de voz no llegó a empezar"
        ws.send_json({"type": "cancel"})
        while True:
            evento = ws.receive_json()
            eventos.append(evento)
            if evento["type"] == "assistant.done":
                break

    assert evento["status"] == "interrumpido"
    assert [e["type"] for e in eventos if e["type"] == "assistant.audio"] == []
    assert len(fake.peticiones("/v1/audio/speech")) == 1


def test_unknown_conversation_is_reported_and_a_new_one_is_used(fake: FakeProvider) -> None:
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        primera = iniciar_sesion(ws, conversacion_id=str(uuid.uuid4()))
        segunda = ws.receive_json()

        assert primera["type"] == "error"
        assert primera["error"]["code"] == "conversacion_no_encontrada"
        assert segunda["type"] == "session.ready"


def test_invalid_utterance_metadata_is_reported_without_closing(fake: FakeProvider) -> None:
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))

    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        ws.send_json({"type": "utterance", "mime": "text/plain", "modo": "pulsar_para_hablar"})
        error = ws.receive_json()
        assert error["type"] == "error"
        assert error["error"]["code"] == "peticion_invalida"

        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
