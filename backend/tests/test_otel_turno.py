"""Trazas OTel del Turno por el contrato WebSocket con exportador en memoria."""

from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytest.importorskip("opentelemetry.sdk", reason="extra [otel] no instalado")

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import SpanKind, StatusCode

from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.main import create_app
from app.models import Conversacion, Perfil, Turno
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE_OTEL = "sk-otel-secreta-31"
TEXTO_USUARIO_1 = "texto-privado-otel-usuario-uno-8c2"
TEXTO_USUARIO_2 = "texto-privado-otel-usuario-dos-4f7"
TEXTO_ASISTENTE_1 = "respuesta-privada-otel-vox-uno-2a6"
TEXTO_ASISTENTE_2 = "respuesta-privada-otel-vox-dos-9d1"
CONTENIDO_RECUERDO = "recuerdo-privado-otel-del-perfil-7b3"
AUDIO_PRIVADO = b"audio-privado-otel-marcador-5e2"


def config_proveedor() -> dict[str, Any]:
    return {
        "preset": "openai",
        "base_url": None,
        "clave": CLAVE_OTEL,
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
def trazas_memoria() -> Iterator[tuple[TracerProvider, InMemorySpanExporter]]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "vox-tests"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    yield provider, exporter
    provider.shutdown()


@contextmanager
def cliente_ws(
    fake: FakeProvider, tracer_provider: TracerProvider | None, **overrides: Any
) -> Iterator[TestClient]:
    opciones: dict[str, Any] = {
        "database_url": DATABASE_URL,
        "openai_base_url": fake.base_url,
        "openai_api_key": None,
        "provider_timeout_seconds": 3.0,
        "otel_exporter_otlp_endpoint": None,
        "otel_exporter_otlp_traces_endpoint": None,
        "otel_sdk_disabled": False,
    }
    opciones.update(overrides)
    app = create_app(Settings(**opciones), tracer_provider=tracer_provider)
    with TestClient(app) as client:
        yield client


def iniciar_sesion(
    ws: Any, *, perfil_id: str | None = None, conversacion_id: str | None = None
) -> dict[str, Any]:
    ws.send_json(
        {
            "type": "session.init",
            "perfil_id": perfil_id or str(uuid.uuid4()),
            "idioma": "es",
            "zona_horaria": "Europe/Madrid",
            "conversacion_id": conversacion_id,
            "proveedor": config_proveedor(),
        }
    )
    respuesta: dict[str, Any] = ws.receive_json()
    assert respuesta["type"] == "session.ready"
    return respuesta


def enviar_audio(ws: Any, audio: bytes = AUDIO_PRIVADO) -> None:
    ws.send_json({"type": "utterance", "mime": "audio/webm", "modo": "pulsar_para_hablar"})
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
        time.sleep(0.01)
    raise AssertionError(f"Tiempo agotado esperando: {descripcion}")


def attrs(span: ReadableSpan) -> dict[str, Any]:
    return dict(span.attributes or {})


def es_hijo_de(hijo: ReadableSpan, padre: ReadableSpan) -> bool:
    return (
        hijo.parent is not None
        and hijo.parent.span_id == padre.context.span_id
        and hijo.context.trace_id == padre.context.trace_id
    )


def spans_de(exporter: InMemorySpanExporter) -> list[ReadableSpan]:
    return list(exporter.get_finished_spans())


def esperar_spans(
    exporter: InMemorySpanExporter,
    condicion: Callable[[list[ReadableSpan]], bool],
    descripcion: str,
    timeout: float = 5.0,
) -> list[ReadableSpan]:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        spans = spans_de(exporter)
        if condicion(spans):
            return spans
        time.sleep(0.02)
    raise AssertionError(f"Tiempo agotado esperando: {descripcion}")


def esperar_span(
    exporter: InMemorySpanExporter, nombre: str, descripcion: str, timeout: float = 5.0
) -> ReadableSpan:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        for span in spans_de(exporter):
            if span.name == nombre:
                return span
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


def serializar_spans(spans: list[ReadableSpan]) -> str:
    datos = [
        {
            "name": span.name,
            "kind": str(span.kind),
            "attributes": {str(clave): valor for clave, valor in attrs(span).items()},
            "events": [
                {"name": evento.name, "attributes": dict(evento.attributes or {})}
                for evento in span.events
            ],
            "status": {
                "status_code": str(span.status.status_code),
                "description": span.status.description,
            },
            "resource": dict(span.resource.attributes),
        }
        for span in spans
    ]
    return json.dumps(datos, ensure_ascii=False, default=str)


def sembrar_conversacion_larga(perfil_id: uuid.UUID, *, turnos: int) -> uuid.UUID:
    async def sembrar() -> uuid.UUID:
        engine = create_engine(DATABASE_URL)
        maker = create_sessionmaker(engine)
        try:
            conversacion_id = uuid.uuid4()
            async with maker() as session:
                session.add(Perfil(id=perfil_id, idioma_preferido="es"))
                await session.flush()
                session.add(
                    Conversacion(
                        id=conversacion_id,
                        perfil_id=perfil_id,
                        titulo="Conversación larga",
                        idioma="es",
                    )
                )
                await session.flush()
                session.add_all(
                    [
                        Turno(
                            id=uuid.uuid4(),
                            conversacion_id=conversacion_id,
                            orden=orden,
                            texto_usuario=f"pregunta {orden}",
                            texto_asistente=f"respuesta {orden}",
                            estado="completado",
                            herramientas=[],
                        )
                        for orden in range(1, turnos + 1)
                    ]
                )
                await session.commit()
            return conversacion_id
        finally:
            await engine.dispose()

    return asyncio.run(sembrar())


def test_turno_con_herramienta_exporta_arbol_de_spans_y_atributos_genai(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.transcriptions.append("¿qué hora es?")
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[{"id": "call_hora", "name": "hora_fecha", "arguments": {}}],
            ),
            ChatReply(texto="Son las doce. Buen día."),
        ]
    )

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        turno_id = eventos[0]["turno_id"]
        conversacion_id = eventos[0]["conversacion_id"]
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(attrs(span).get("vox.llm.operacion") == "extraccion" for span in lista)
                and any(span.name == "vox.tts.synthesize" for span in lista)
            ),
            "spans del Turno y de la extracción en segundo plano",
        )

    raices = [span for span in spans if span.name == "invoke_agent Vox"]
    assert len(raices) == 1
    raiz = raices[0]
    assert raiz.parent is None
    assert raiz.kind is SpanKind.INTERNAL
    attrs_raiz = attrs(raiz)
    assert attrs_raiz["gen_ai.operation.name"] == "invoke_agent"
    assert attrs_raiz["gen_ai.agent.name"] == "vox"
    assert attrs_raiz["gen_ai.provider.name"] == "openai"
    assert attrs_raiz["gen_ai.conversation.id"] == conversacion_id
    assert attrs_raiz["vox.turno_id"] == turno_id
    assert attrs_raiz["vox.idioma"] == "es"
    assert attrs_raiz["vox.turn.status"] == "completado"
    assert "error.type" not in attrs_raiz
    assert raiz.status.status_code is not StatusCode.ERROR

    hijos = [span for span in spans if span is not raiz]
    assert len(hijos) == 10
    span_extraccion = next(span for span in hijos if span.name == "vox.memory.extract")
    assert es_hijo_de(span_extraccion, raiz)
    for span in hijos:
        assert span.end_time is not None
        if span is span_extraccion:
            continue
        if attrs(span).get("vox.llm.operacion") == "extraccion":
            assert es_hijo_de(span, span_extraccion), span.name
            continue
        if span.name == "embeddings text-embedding-3-small":
            assert span.parent is not None
            padre_embedding = next(
                candidato for candidato in spans if candidato.context.span_id == span.parent.span_id
            )
            assert padre_embedding.name == "search_memory"
            assert es_hijo_de(padre_embedding, raiz)
            continue
        assert es_hijo_de(span, raiz), span.name

    recuperacion = [span for span in hijos if span.name == "search_memory"]
    assert len(recuperacion) == 1
    assert recuperacion[0].kind is SpanKind.INTERNAL
    attrs_rec = attrs(recuperacion[0])
    assert attrs_rec["gen_ai.operation.name"] == "search_memory"
    assert attrs_rec["vox.memory.modo"] == "fallback"
    assert attrs_rec["vox.memory.fallback"] is True
    assert attrs_rec["vox.memory.fallback_motivo"] == "vacio"
    assert attrs_rec["gen_ai.memory.record.count"] == 0
    assert isinstance(attrs_rec["vox.memory.duracion_ms"], float)
    assert "error.type" not in attrs_rec

    stt = [span for span in hijos if span.name == "vox.stt.transcribe"]
    assert len(stt) == 1
    assert stt[0].kind is SpanKind.CLIENT
    attrs_stt = attrs(stt[0])
    assert attrs_stt["vox.stt.modelo"] == "gpt-4o-mini-transcribe"
    assert attrs_stt["vox.stt.mime"] == "audio/webm"
    assert attrs_stt["vox.stt.audio_bytes"] == len(AUDIO_PRIVADO)
    assert attrs_stt["vox.stt.idioma"] == "es"
    assert isinstance(attrs_stt["vox.stt.duracion_ms"], float)
    assert attrs_stt["vox.stt.duracion_ms"] >= 0
    assert "error.type" not in attrs_stt
    assert "gen_ai.operation.name" not in attrs_stt
    assert stt[0].status.status_code is not StatusCode.ERROR

    llm = [span for span in hijos if span.name == "chat gpt-4o-mini"]
    assert len(llm) == 3
    por_operacion: dict[str, list[ReadableSpan]] = {}
    for span in llm:
        assert span.kind is SpanKind.CLIENT
        attrs_llm = attrs(span)
        assert attrs_llm["gen_ai.operation.name"] == "chat"
        assert attrs_llm["gen_ai.provider.name"] == "openai"
        assert attrs_llm["gen_ai.request.model"] == "gpt-4o-mini"
        assert attrs_llm["gen_ai.response.model"] == "fake-model"
        assert attrs_llm["gen_ai.usage.input_tokens"] == 11
        assert attrs_llm["gen_ai.usage.output_tokens"] == 7
        assert attrs_llm["gen_ai.conversation.id"] == conversacion_id
        assert "error.type" not in attrs_llm
        assert span.status.status_code is not StatusCode.ERROR
        assert list(span.events) == []
        por_operacion.setdefault(attrs_llm["vox.llm.operacion"], []).append(span)
    assert sorted(por_operacion) == ["chat", "extraccion"]

    chats = sorted(por_operacion["chat"], key=lambda span: span.start_time or 0)
    assert len(chats) == 2
    assert list(attrs(chats[0])["gen_ai.response.finish_reasons"]) == ["tool_calls"]
    assert attrs(chats[0])["gen_ai.request.stream"] is True
    assert list(attrs(chats[1])["gen_ai.response.finish_reasons"]) == ["stop"]
    assert attrs(chats[1])["gen_ai.request.stream"] is True

    extraccion = por_operacion["extraccion"][0]
    assert list(attrs(extraccion)["gen_ai.response.finish_reasons"]) == ["stop"]
    assert "gen_ai.request.stream" not in attrs(extraccion)
    assert attrs(extraccion)["gen_ai.output.type"] == "json"

    herramientas = [span for span in hijos if span.name == "execute_tool hora_fecha"]
    assert len(herramientas) == 1
    assert herramientas[0].kind is SpanKind.INTERNAL
    attrs_tool = attrs(herramientas[0])
    assert attrs_tool["gen_ai.operation.name"] == "execute_tool"
    assert attrs_tool["gen_ai.tool.name"] == "hora_fecha"
    assert attrs_tool["gen_ai.tool.call.id"] == "call_hora"
    assert attrs_tool["gen_ai.tool.type"] == "function"
    assert attrs_tool["vox.tool.ok"] is True
    assert isinstance(attrs_tool["vox.tool.duracion_ms"], float)
    assert attrs_tool["vox.tool.duracion_ms"] >= 0
    assert "error.type" not in attrs_tool
    assert herramientas[0].status.status_code is not StatusCode.ERROR

    tts = sorted(
        [span for span in hijos if span.name == "vox.tts.synthesize"],
        key=lambda span: span.start_time or 0,
    )
    assert len(tts) == 2
    assert [attrs(span)["vox.tts.caracteres"] for span in tts] == [
        len("Son las doce."),
        len("Buen día."),
    ]
    for span in tts:
        assert span.kind is SpanKind.CLIENT
        attrs_tts = attrs(span)
        assert attrs_tts["vox.tts.modelo"] == "gpt-4o-mini-tts"
        assert attrs_tts["vox.tts.voz"] == "nova"
        assert attrs_tts["vox.tts.idioma"] == "es"
        assert attrs_tts["vox.tts.audio_bytes"] == len(fake.speech_wav)
        assert isinstance(attrs_tts["vox.tts.duracion_ms"], float)
        assert attrs_tts["vox.tts.duracion_ms"] >= 0
        assert "error.type" not in attrs_tts
        assert span.status.status_code is not StatusCode.ERROR


def test_herramienta_con_error_estructurado_marca_ok_false_y_error_type(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.transcriptions.append("abre un enlace")
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[
                    {
                        "id": "call_abrir",
                        "name": "abrir_web",
                        "arguments": {"url": "javascript:alert(1)"},
                    }
                ],
            ),
            ChatReply(texto="No puedo abrir ese enlace."),
        ]
    )

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(span.name == "execute_tool abrir_web" for span in lista)
                and any(attrs(span).get("vox.llm.operacion") == "extraccion" for span in lista)
            ),
            "span de Herramienta fallida y extracción",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    assert attrs(raiz)["vox.turn.status"] == "completado"
    assert raiz.status.status_code is not StatusCode.ERROR

    tools = [span for span in spans if span.name == "execute_tool abrir_web"]
    assert len(tools) == 1
    tool = tools[0]
    assert es_hijo_de(tool, raiz)
    assert attrs(tool)["gen_ai.operation.name"] == "execute_tool"
    assert attrs(tool)["gen_ai.tool.name"] == "abrir_web"
    assert attrs(tool)["gen_ai.tool.call.id"] == "call_abrir"
    assert attrs(tool)["gen_ai.tool.type"] == "function"
    assert attrs(tool)["vox.tool.ok"] is False
    assert attrs(tool)["error.type"] == "url_invalida"
    assert isinstance(attrs(tool)["vox.tool.duracion_ms"], float)
    assert tool.status.status_code is StatusCode.ERROR
    assert "javascript:alert(1)" not in serializar_spans([tool])


def test_fallo_del_proveedor_en_llm_marca_error_en_raiz_y_span_de_chat(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.transcriptions.append("hola")
    fake.mode_por_ruta["/v1/chat/completions"] = "500"

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        aceptado = ws.receive_json()
        assert aceptado["type"] == "turn.accepted"
        fallo = recibir_hasta(ws, "turn.failed")[-1]
        assert fallo["code"] == "proveedor_no_disponible"
        turno_id = aceptado["turno_id"]
        raiz = esperar_span(exporter, "invoke_agent Vox", "span raíz del Turno fallido")

    attrs_raiz = attrs(raiz)
    assert attrs_raiz["vox.turno_id"] == turno_id
    assert attrs_raiz["vox.turn.status"] == "fallido"
    assert attrs_raiz["error.type"] == "proveedor_no_disponible"
    assert raiz.status.status_code is StatusCode.ERROR

    spans = spans_de(exporter)
    stt = [span for span in spans if span.name == "vox.stt.transcribe"]
    assert len(stt) == 1
    assert "error.type" not in attrs(stt[0])
    assert stt[0].status.status_code is not StatusCode.ERROR

    llm = [span for span in spans if span.name == "chat gpt-4o-mini"]
    assert len(llm) == 1
    assert es_hijo_de(llm[0], raiz)
    attrs_llm = attrs(llm[0])
    assert attrs_llm["gen_ai.operation.name"] == "chat"
    assert attrs_llm["error.type"] == "proveedor_no_disponible"
    assert "gen_ai.usage.input_tokens" not in attrs_llm
    assert "gen_ai.usage.output_tokens" not in attrs_llm
    assert "gen_ai.response.finish_reasons" not in attrs_llm
    assert llm[0].status.status_code is StatusCode.ERROR
    assert list(llm[0].events) == []
    assert not any(span.name == "vox.tts.synthesize" for span in spans)
    assert not any(span.name == "execute_tool hora_fecha" for span in spans)
    assert "Internal error" not in serializar_spans(spans)


def test_fallo_del_proveedor_en_stt_marca_error_en_raiz_y_span_stt(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.mode = "401"

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        aceptado = ws.receive_json()
        assert aceptado["type"] == "turn.accepted"
        fallo = ws.receive_json()
        assert fallo["type"] == "turn.failed"
        assert fallo["code"] == "clave_invalida"
        turno_id = aceptado["turno_id"]
        raiz = esperar_span(exporter, "invoke_agent Vox", "span raíz con fallo de STT")

    attrs_raiz = attrs(raiz)
    assert attrs_raiz["vox.turno_id"] == turno_id
    assert attrs_raiz["vox.turn.status"] == "fallido"
    assert attrs_raiz["error.type"] == "clave_invalida"
    assert raiz.status.status_code is StatusCode.ERROR

    spans = spans_de(exporter)
    stt = [span for span in spans if span.name == "vox.stt.transcribe"]
    assert len(stt) == 1
    assert es_hijo_de(stt[0], raiz)
    assert attrs(stt[0])["error.type"] == "clave_invalida"
    assert stt[0].status.status_code is StatusCode.ERROR
    assert not any(span.name == "chat gpt-4o-mini" for span in spans)
    assert not any(span.name == "vox.tts.synthesize" for span in spans)
    serializado = serializar_spans(spans)
    assert "Incorrect API key provided" not in serializado
    assert CLAVE_OTEL not in serializado


def test_fallo_del_proveedor_en_tts_marca_error_en_span_tts_y_raiz(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))
    fake.mode_por_ruta["/v1/audio/speech"] = "500"

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        aceptado = ws.receive_json()
        assert aceptado["type"] == "turn.accepted"
        fallo = recibir_hasta(ws, "turn.failed")[-1]
        assert fallo["code"] == "proveedor_no_disponible"
        turno_id = aceptado["turno_id"]
        raiz = esperar_span(exporter, "invoke_agent Vox", "span raíz con fallo de TTS")

    attrs_raiz = attrs(raiz)
    assert attrs_raiz["vox.turno_id"] == turno_id
    assert attrs_raiz["vox.turn.status"] == "fallido"
    assert attrs_raiz["error.type"] == "proveedor_no_disponible"
    assert raiz.status.status_code is StatusCode.ERROR

    spans = spans_de(exporter)
    tts = [span for span in spans if span.name == "vox.tts.synthesize"]
    assert len(tts) == 1
    assert es_hijo_de(tts[0], raiz)
    attrs_tts = attrs(tts[0])
    assert attrs_tts["vox.tts.caracteres"] == len("Hola.")
    assert attrs_tts["error.type"] == "proveedor_no_disponible"
    assert isinstance(attrs_tts["vox.tts.duracion_ms"], float)
    assert tts[0].status.status_code is StatusCode.ERROR

    chat = [span for span in spans if span.name == "chat gpt-4o-mini"]
    assert len(chat) == 1
    assert es_hijo_de(chat[0], raiz)
    assert "error.type" not in attrs(chat[0])
    assert chat[0].status.status_code is not StatusCode.ERROR


def test_turno_interrumpido_cierra_spans_como_interrumpido_sin_error(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.transcriptions.append("cuéntame algo")
    fake.chat_replies.append(ChatReply(texto="Uno dos tres cuatro cinco", retraso=0.1))

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        while True:
            evento = ws.receive_json()
            if evento["type"] == "assistant.delta":
                break
        ws.send_json({"type": "cancel", "turno_id": evento["turno_id"]})
        while True:
            evento = ws.receive_json()
            if evento["type"] == "assistant.done":
                break
        assert evento["status"] == "interrumpido"
        turno_id = evento["turno_id"]
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(span.name == "invoke_agent Vox" for span in lista)
                and any(attrs(span).get("vox.llm.operacion") == "extraccion" for span in lista)
            ),
            "raíz interrumpida y extracción en segundo plano",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    assert attrs(raiz)["vox.turno_id"] == turno_id
    assert attrs(raiz)["vox.turn.status"] == "interrumpido"
    assert "error.type" not in attrs(raiz)
    assert raiz.status.status_code is not StatusCode.ERROR

    chat = [
        span
        for span in spans
        if span.name == "chat gpt-4o-mini" and attrs(span).get("vox.llm.operacion") == "chat"
    ]
    assert len(chat) == 1
    assert es_hijo_de(chat[0], raiz)
    attrs_chat = attrs(chat[0])
    assert "error.type" not in attrs_chat
    assert chat[0].status.status_code is not StatusCode.ERROR
    assert "gen_ai.usage.input_tokens" not in attrs_chat
    assert "gen_ai.response.finish_reasons" not in attrs_chat
    assert not any(span.name == "vox.tts.synthesize" for span in spans)


def test_interrupcion_durante_tts_cierra_span_tts_sin_error(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.transcriptions.append("cuéntame algo")
    fake.chat_replies.append(ChatReply(texto="Primera frase. Segunda frase."))
    fake.speech_delay_seconds = 0.5

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        while True:
            evento = ws.receive_json()
            if evento["type"] == "assistant.delta":
                break
        esperar(lambda: bool(fake.peticiones("/v1/audio/speech")), "síntesis TTS iniciada")
        ws.send_json({"type": "cancel"})
        while True:
            evento = ws.receive_json()
            if evento["type"] == "assistant.done":
                break
        assert evento["status"] == "interrumpido"
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(span.name == "invoke_agent Vox" for span in lista)
                and any(span.name == "vox.tts.synthesize" for span in lista)
                and any(attrs(span).get("vox.llm.operacion") == "extraccion" for span in lista)
            ),
            "raíz, TTS interrumpido y extracción",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    assert attrs(raiz)["vox.turn.status"] == "interrumpido"
    assert "error.type" not in attrs(raiz)
    assert raiz.status.status_code is not StatusCode.ERROR

    tts = [span for span in spans if span.name == "vox.tts.synthesize"]
    assert len(tts) == 1
    assert es_hijo_de(tts[0], raiz)
    attrs_tts = attrs(tts[0])
    assert attrs_tts["vox.tts.caracteres"] == len("Primera frase.")
    assert "error.type" not in attrs_tts
    assert tts[0].status.status_code is not StatusCode.ERROR

    chat = [
        span
        for span in spans
        if span.name == "chat gpt-4o-mini" and attrs(span).get("vox.llm.operacion") == "chat"
    ]
    assert len(chat) == 1
    assert "error.type" not in attrs(chat[0])
    assert chat[0].status.status_code is not StatusCode.ERROR
    assert "gen_ai.response.finish_reasons" not in attrs(chat[0])


def test_resumen_rodante_exporta_inferencia_hija_con_operacion_resumen(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil_id = uuid.uuid4()
    conversacion_id = sembrar_conversacion_larga(perfil_id, turnos=13)
    fake.transcriptions.append("nueva pregunta")
    fake.completion_replies.append("Resumen integrado de la conversación.")
    fake.chat_replies.append(ChatReply(texto="Respuesta nueva."))

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=str(perfil_id), conversacion_id=str(conversacion_id))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        assert eventos[0]["conversacion_id"] == str(conversacion_id)
        turno_id = eventos[0]["turno_id"]
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(attrs(span).get("vox.llm.operacion") == "resumen" for span in lista)
                and any(attrs(span).get("vox.llm.operacion") == "extraccion" for span in lista)
            ),
            "spans de resumen, chat y extracción",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    assert attrs(raiz)["gen_ai.conversation.id"] == str(conversacion_id)
    assert attrs(raiz)["vox.turno_id"] == turno_id
    assert attrs(raiz)["vox.turn.status"] == "completado"

    resumen = [span for span in spans if attrs(span).get("vox.llm.operacion") == "resumen"]
    assert len(resumen) == 1
    span = resumen[0]
    assert span.name == "chat gpt-4o-mini"
    assert span.kind is SpanKind.CLIENT
    assert es_hijo_de(span, raiz)
    attrs_resumen = attrs(span)
    assert attrs_resumen["gen_ai.operation.name"] == "chat"
    assert attrs_resumen["gen_ai.conversation.id"] == str(conversacion_id)
    assert attrs_resumen["gen_ai.request.model"] == "gpt-4o-mini"
    assert attrs_resumen["gen_ai.response.model"] == "fake-model"
    assert attrs_resumen["gen_ai.usage.input_tokens"] == 11
    assert attrs_resumen["gen_ai.usage.output_tokens"] == 7
    assert list(attrs_resumen["gen_ai.response.finish_reasons"]) == ["stop"]
    assert "gen_ai.request.stream" not in attrs_resumen
    assert "error.type" not in attrs_resumen
    assert span.status.status_code is not StatusCode.ERROR


def test_llm_sin_uso_reportado_omite_atributos_de_tokens(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    fake.usage = None
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: any(
                attrs(span).get("vox.llm.operacion") == "extraccion" for span in lista
            ),
            "extracción en segundo plano",
        )

    llm = [span for span in spans if span.name == "chat gpt-4o-mini"]
    assert len(llm) == 2
    for span in llm:
        attrs_llm = attrs(span)
        assert "gen_ai.usage.input_tokens" not in attrs_llm
        assert "gen_ai.usage.output_tokens" not in attrs_llm
        assert attrs_llm["gen_ai.response.model"] == "fake-model"
        assert list(attrs_llm["gen_ai.response.finish_reasons"]) == ["stop"]
        assert "error.type" not in attrs_llm


def test_spans_no_contienen_texto_clave_recuerdos_audio_ni_vectores(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    fake.transcriptions.extend([TEXTO_USUARIO_1, TEXTO_USUARIO_2])
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[
                    {
                        "id": "call_guardar",
                        "name": "recuerdo",
                        "arguments": {
                            "accion": "guardar",
                            "contenido": CONTENIDO_RECUERDO,
                        },
                    }
                ],
            ),
            ChatReply(texto=TEXTO_ASISTENTE_1),
            ChatReply(
                texto="",
                tool_calls=[{"id": "call_hora", "name": "hora_fecha", "arguments": {}}],
            ),
            ChatReply(texto=TEXTO_ASISTENTE_2),
        ]
    )

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos_1 = recibir_hasta(ws, "assistant.done")
        assert eventos_1[-1]["status"] == "completado"
        esperar(
            lambda: len(client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()) == 1,
            "Recuerdo guardado en el Perfil",
        )
        esperar(lambda: len(extracciones(fake)) >= 1, "primera extracción en segundo plano")

        enviar_audio(ws)
        eventos_2 = recibir_hasta(ws, "assistant.done")
        assert eventos_2[-1]["status"] == "completado"
        assert eventos_2[0]["conversacion_id"] == eventos_1[0]["conversacion_id"]
        esperar(lambda: len(extracciones(fake)) >= 2, "segunda extracción en segundo plano")

        spans = esperar_spans(
            exporter,
            lambda lista: (
                len([s for s in lista if s.name == "invoke_agent Vox"]) == 2
                and len([s for s in lista if attrs(s).get("vox.llm.operacion") == "extraccion"])
                == 2
                and len([s for s in lista if s.name == "vox.tts.synthesize"]) == 2
            ),
            "spans de los dos Turnos completos",
        )

    chats = [
        peticion
        for peticion in fake.peticiones("/v1/chat/completions")
        if isinstance(peticion.get("json"), dict) and peticion["json"].get("stream")
    ]
    chat_segundo = next(
        peticion
        for peticion in chats
        if any(
            mensaje.get("role") == "user" and mensaje.get("content") == TEXTO_USUARIO_2
            for mensaje in peticion["json"]["messages"]
        )
    )
    assert CONTENIDO_RECUERDO in chat_segundo["json"]["messages"][0]["content"]

    nombres = [span.name for span in spans]
    assert nombres.count("invoke_agent Vox") == 2
    assert nombres.count("vox.stt.transcribe") == 2
    assert nombres.count("execute_tool recuerdo") == 1
    assert nombres.count("execute_tool hora_fecha") == 1
    assert nombres.count("vox.tts.synthesize") == 2

    vector = FakeProvider._vector_determinista(CONTENIDO_RECUERDO, 1536)
    audio_b64 = base64.b64encode(AUDIO_PRIVADO).decode("ascii")
    serializado = serializar_spans(spans)
    for privado in (
        CLAVE_OTEL,
        TEXTO_USUARIO_1,
        TEXTO_USUARIO_2,
        TEXTO_ASISTENTE_1,
        TEXTO_ASISTENTE_2,
        CONTENIDO_RECUERDO,
        AUDIO_PRIVADO.decode("ascii"),
        audio_b64,
        json.dumps(vector),
        repr(vector[0]),
        repr(vector[1]),
    ):
        assert privado not in serializado

    claves_prohibidas = {
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
        "gen_ai.tool.definitions",
        "gen_ai.tool.call.arguments",
        "gen_ai.tool.call.result",
        "gen_ai.prompt.variables",
    }
    for span in spans:
        assert set(attrs(span)).isdisjoint(claves_prohibidas), span.name
        assert list(span.events) == [], span.name
        assert span.status.description is None, span.name
    assert any(span.name == "vox.tts.synthesize" for span in spans)


def test_sin_endpoint_ni_proveedor_inyectado_es_noop_y_el_turno_funciona(
    fake: FakeProvider,
) -> None:
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))
    settings = Settings(
        database_url=DATABASE_URL,
        openai_base_url=fake.base_url,
        openai_api_key=None,
        provider_timeout_seconds=3.0,
        otel_exporter_otlp_endpoint=None,
        otel_exporter_otlp_traces_endpoint=None,
        otel_sdk_disabled=False,
    )
    app = create_app(settings, tracer_provider=None)
    assert app.state.trazas.activo is False
    assert app.state.trazas.proveedor is None

    with TestClient(app) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        esperar(lambda: len(extracciones(fake)) >= 1, "extracción en segundo plano")
    assert app.state.trazas.activo is False


def test_lifespan_fuerza_flush_de_spans_pendientes_al_apagar(fake: FakeProvider) -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "vox-test-batch"}))
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=60_000))
    fake.transcriptions.append("hola")
    fake.chat_replies.append(ChatReply(texto="Hola."))
    try:
        with (
            cliente_ws(fake, provider) as client,
            client.websocket_connect("/ws/conversation") as ws,
        ):
            iniciar_sesion(ws)
            enviar_audio(ws)
            eventos = recibir_hasta(ws, "assistant.done")
            assert eventos[-1]["status"] == "completado"
            esperar(lambda: len(extracciones(fake)) >= 1, "extracción en segundo plano iniciada")
            assert exporter.get_finished_spans() == ()
        nombres = {span.name for span in exporter.get_finished_spans()}
        assert "invoke_agent Vox" in nombres
        assert "vox.stt.transcribe" in nombres
        assert "chat gpt-4o-mini" in nombres
    finally:
        provider.shutdown()
