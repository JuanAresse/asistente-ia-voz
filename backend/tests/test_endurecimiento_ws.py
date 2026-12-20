import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import create_app
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE = "sk-endurecimiento-123"
_POR_DEFECTO: Any = object()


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


def esperar(condicion: Callable[[], bool], descripcion: str, timeout: float = 5.0) -> None:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if condicion():
            return
        time.sleep(0.02)
    raise AssertionError(f"Tiempo agotado esperando: {descripcion}")


def turno_completado(
    ws: Any,
    fake: FakeProvider,
    transcripcion: str,
    texto: str = "Respuesta.",
) -> list[dict[str, Any]]:
    fake.transcriptions.append(transcripcion)
    fake.chat_replies.append(ChatReply(texto=texto))
    enviar_audio(ws)
    return recibir_hasta(ws, "assistant.done")


def test_all_provider_errors_map_to_stable_codes_and_failed_turns_keep_history_and_memories(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": "El Usuario se llama Ana"}]}
    )
    with cliente_ws(fake, provider_timeout_seconds=0.25) as client:
        with client.websocket_connect("/ws/conversation") as ws:
            ready = iniciar_sesion(ws, perfil_id=perfil)
            assert ready["type"] == "session.ready"
            eventos_iniciales = turno_completado(ws, fake, "hola", "Hola, Ana.")
            conversacion_id = eventos_iniciales[0]["conversacion_id"]
            turno_inicial = eventos_iniciales[0]["turno_id"]
            esperar(
                lambda: len(client.get("/api/memories", headers=cabeceras(perfil)).json()) == 1,
                "Recuerdo extraído del primer Turno",
            )

            casos: list[tuple[str, str, float | None]] = [
                ("401", "clave_invalida", None),
                ("402", "sin_saldo", None),
                ("429", "limite_velocidad", 7),
                ("insufficient_quota", "sin_saldo", None),
                ("500", "proveedor_no_disponible", None),
                ("403", "peticion_invalida", None),
                ("timeout", "tiempo_agotado", None),
            ]
            for modo, codigo_esperado, retry_esperado in casos:
                fake.delay_seconds = 0.5 if modo == "timeout" else 0.0
                fake.mode = "ok" if modo == "timeout" else modo
                enviar_audio(ws)
                aceptado = ws.receive_json()
                assert aceptado["type"] == "turn.accepted"
                fallo = ws.receive_json()
                assert fallo["type"] == "turn.failed"
                assert fallo["turno_id"] == aceptado["turno_id"]
                assert fallo["code"] == codigo_esperado
                if retry_esperado is not None:
                    assert fallo["retry_after"] == retry_esperado
                else:
                    assert "retry_after" not in fallo
                serializado = str(fallo)
                assert CLAVE not in serializado
                assert "Incorrect API key provided" not in serializado
                assert "Internal error" not in serializado
                assert "Rate limit reached" not in serializado

            fake.mode = "ok"
            fake.delay_seconds = 0.0
            # Deja que el handler lento del caso de tiempo agotado termine antes de encolar
            # la siguiente transcripción (su respuesta llega tarde al cliente que ya expiró).
            time.sleep(0.6)
            final = turno_completado(ws, fake, "sigo aquí", "Seguimos.")
            assert final[0]["conversacion_id"] == conversacion_id
            assert final[-1]["status"] == "completado"

        detalle = client.get(f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil))
        assert detalle.status_code == 200
        turnos = detalle.json()["turnos"]
        assert turnos[0]["id"] == turno_inicial
        assert turnos[0]["estado"] == "completado"
        assert turnos[0]["texto_usuario"] == "hola"
        assert turnos[0]["texto_asistente"] == "Hola, Ana."
        assert len(turnos) == 2 + len(casos)
        assert all(turno["estado"] == "fallido" for turno in turnos[1:-1])
        assert turnos[-1]["estado"] == "completado"
        assert turnos[-1]["texto_usuario"] == "sigo aquí"
        assert CLAVE not in detalle.text

        memorias = client.get("/api/memories", headers=cabeceras(perfil))
        assert memorias.status_code == 200
        assert [item["contenido"] for item in memorias.json()] == ["El Usuario se llama Ana"]


def test_chat_and_tts_failures_mid_turn_persist_failed_with_previous_turns(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        primeros = turno_completado(ws, fake, "hola", "Hola.")
        conversacion_id = primeros[0]["conversacion_id"]
        turno_previo = primeros[0]["turno_id"]

        fake.mode_por_ruta = {"/v1/chat/completions": "500"}
        fake.transcriptions.append("falla el chat")
        enviar_audio(ws)
        aceptado_chat = ws.receive_json()
        assert aceptado_chat["type"] == "turn.accepted"
        transcript = ws.receive_json()
        assert transcript == {
            "type": "transcript.user",
            "turno_id": aceptado_chat["turno_id"],
            "text": "falla el chat",
        }
        fallo_chat = ws.receive_json()
        assert fallo_chat["type"] == "turn.failed"
        assert fallo_chat["code"] == "proveedor_no_disponible"

        fake.mode_por_ruta = {"/v1/audio/speech": "500"}
        fake.transcriptions.append("falla la voz")
        fake.chat_replies.append(ChatReply(texto="Hola. Adiós."))
        enviar_audio(ws)
        aceptado_voz = ws.receive_json()
        assert aceptado_voz["type"] == "turn.accepted"
        eventos = recibir_hasta(ws, "turn.failed")
        assert eventos[-1]["code"] == "proveedor_no_disponible"

        fake.mode_por_ruta = {}
        final = turno_completado(ws, fake, "de vuelta", "De vuelta.")
        assert final[0]["conversacion_id"] == conversacion_id

    detalle = client.get(f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil))
    turnos = detalle.json()["turnos"]
    assert [turno["estado"] for turno in turnos] == [
        "completado",
        "fallido",
        "fallido",
        "completado",
    ]
    assert turnos[0]["id"] == turno_previo
    assert turnos[1]["texto_usuario"] == "falla el chat"
    assert turnos[2]["texto_usuario"] == "falla la voz"


def test_websocket_disconnect_mid_turn_marks_turn_failed_and_keeps_memories(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": "Vive en Madrid"}]}
    )
    with cliente_ws(fake) as client:
        with client.websocket_connect("/ws/conversation") as ws:
            iniciar_sesion(ws, perfil_id=perfil)
            eventos = turno_completado(ws, fake, "hola", "Hola.")
            conversacion_id = eventos[0]["conversacion_id"]
            esperar(
                lambda: len(client.get("/api/memories", headers=cabeceras(perfil)).json()) == 1,
                "Recuerdo previo guardado",
            )

            fake.transcriptions.append("me voy a mitad")
            fake.chat_replies.append(ChatReply(texto="Uno. Dos. Tres. Cuatro. Cinco.", retraso=0.1))
            enviar_audio(ws)
            aceptado = ws.receive_json()
            assert aceptado["type"] == "turn.accepted"
            while True:
                evento = ws.receive_json()
                if evento["type"] == "assistant.delta":
                    break

        def turno_fallido_persistido() -> bool:
            respuesta = client.get(
                f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil)
            )
            if respuesta.status_code != 200:
                return False
            turnos = respuesta.json()["turnos"]
            return len(turnos) == 2 and turnos[-1]["estado"] == "fallido"

        esperar(turno_fallido_persistido, "Turno persistido como fallido tras el corte")
        detalle = client.get(
            f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil)
        ).json()
        assert detalle["turnos"][0]["estado"] == "completado"
        assert detalle["turnos"][1]["texto_usuario"] == "me voy a mitad"
        memorias = client.get("/api/memories", headers=cabeceras(perfil)).json()
        assert [item["contenido"] for item in memorias] == ["Vive en Madrid"]

        with client.websocket_connect("/ws/conversation") as ws2:
            listo = iniciar_sesion(ws2, perfil_id=perfil, conversacion_id=conversacion_id)
            assert listo["type"] == "session.ready"
            final = turno_completado(ws2, fake, "continúo", "Continuamos.")
            assert final[0]["conversacion_id"] == conversacion_id
        detalle_final = client.get(
            f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil)
        ).json()
        assert [turno["estado"] for turno in detalle_final["turnos"]] == [
            "completado",
            "fallido",
            "completado",
        ]


def test_websocket_and_turn_rate_limits_are_configurable_per_ip(fake: FakeProvider) -> None:
    perfil = str(uuid.uuid4())
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))
    with cliente_ws(
        fake,
        rate_limit_ws_connections=2,
        rate_limit_turns=1,
        rate_limit_window_seconds=60,
    ) as client:
        with client.websocket_connect("/ws/conversation") as ws1:
            listo = iniciar_sesion(ws1, perfil_id=perfil)
            assert listo["type"] == "session.ready"
            eventos = turno_completado(ws1, fake, "hola", "Hola.")
            conversacion_id = eventos[0]["conversacion_id"]

            enviar_audio(ws1)
            fallo_turno = ws1.receive_json()
            assert fallo_turno["type"] == "turn.failed"
            assert fallo_turno["code"] == "limite_velocidad"
            assert fallo_turno["retry_after"] >= 1
            assert CLAVE not in str(fallo_turno)

            with client.websocket_connect("/ws/conversation") as ws2:
                assert iniciar_sesion(ws2, perfil_id=perfil)["type"] == "session.ready"

            with client.websocket_connect("/ws/conversation") as ws3:
                error = ws3.receive_json()
                assert error["type"] == "error"
                assert error["error"]["code"] == "limite_velocidad"
                assert error["error"]["retry_after"] >= 1
                with pytest.raises(WebSocketDisconnect):
                    ws3.receive_json()

            with client.websocket_connect(
                "/ws/conversation", headers={"X-Forwarded-For": "203.0.113.7, 10.0.0.1"}
            ) as ws_otra_ip:
                assert iniciar_sesion(ws_otra_ip, perfil_id=perfil)["type"] == "session.ready"

        detalle = client.get(
            f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil)
        ).json()
        assert len(detalle["turnos"]) == 1
        assert detalle["turnos"][0]["estado"] == "completado"


def test_rate_limit_window_expires(fake: FakeProvider) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(
        fake,
        rate_limit_ws_connections=1,
        rate_limit_turns=100,
        rate_limit_window_seconds=0.2,
    ) as client:
        with client.websocket_connect("/ws/conversation") as ws1:
            assert iniciar_sesion(ws1, perfil_id=perfil)["type"] == "session.ready"
        time.sleep(0.25)
        with client.websocket_connect("/ws/conversation") as ws2:
            assert iniciar_sesion(ws2, perfil_id=perfil)["type"] == "session.ready"


def test_reconnect_resumes_session_conversation_and_delivers_pending_notice_once(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    with cliente_ws(fake) as client:
        with client.websocket_connect("/ws/conversation") as ws:
            assert iniciar_sesion(ws, perfil_id=perfil, idioma="es")["type"] == "session.ready"
            eventos = turno_completado(ws, fake, "antes del corte", "Antes.")
            conversacion_id = eventos[0]["conversacion_id"]

        due_at_dt = datetime.now(UTC) + timedelta(milliseconds=1500)
        creado = client.post(
            "/api/avisos",
            headers=cabeceras(perfil),
            json={
                "tipo": "recordatorio",
                "texto": "Entregar al reconectar",
                "due_at": due_at_dt.isoformat(),
            },
        )
        assert creado.status_code == 201
        aviso_id = creado.json()["id"]
        restante = (due_at_dt - datetime.now(UTC)).total_seconds()
        if restante > 0:
            time.sleep(restante + 0.2)
        pendientes = client.get("/api/avisos", headers=cabeceras(perfil)).json()
        assert [(aviso["id"], aviso["estado"]) for aviso in pendientes] == [(aviso_id, "pendiente")]

        with client.websocket_connect("/ws/conversation") as ws2:
            listo = iniciar_sesion(
                ws2, perfil_id=perfil, idioma="es", conversacion_id=conversacion_id
            )
            assert listo["type"] == "session.ready"
            aviso = ws2.receive_json()
            assert aviso["type"] == "aviso.due"
            assert aviso["aviso_id"] == aviso_id
            assert aviso["texto"] == "Entregar al reconectar"
            assert aviso["estado"] == "entregado"

            segundo = turno_completado(ws2, fake, "después del corte", "Después.")
            assert segundo[0]["conversacion_id"] == conversacion_id

        lista = client.get("/api/conversations", headers=cabeceras(perfil)).json()
        assert [conversacion["id"] for conversacion in lista] == [conversacion_id]
        detalle = client.get(
            f"/api/conversations/{conversacion_id}", headers=cabeceras(perfil)
        ).json()
        assert [turno["texto_usuario"] for turno in detalle["turnos"]] == [
            "antes del corte",
            "después del corte",
        ]
        avisos = client.get("/api/avisos", headers=cabeceras(perfil)).json()
        assert [(aviso["id"], aviso["estado"]) for aviso in avisos] == [(aviso_id, "entregado")]

        with client.websocket_connect("/ws/conversation") as ws3:
            assert (
                iniciar_sesion(ws3, perfil_id=perfil, idioma="es", conversacion_id=conversacion_id)[
                    "type"
                ]
                == "session.ready"
            )
            ws3.send_json({"type": "ping"})
            assert ws3.receive_json() == {"type": "pong"}
