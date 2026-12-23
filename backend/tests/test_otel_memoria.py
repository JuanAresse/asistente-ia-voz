"""Trazas OTel de Memoria: recuperación, extracción, embeddings y privacidad."""

from __future__ import annotations

import asyncio
import base64
import json
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

pytest.importorskip("opentelemetry.sdk", reason="extra [otel] no instalado")

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import SpanKind, StatusCode
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.main import create_app
from app.observability.metricas import MetricasTurno
from app.observability.trazas import (
    OPERACION_BUSCAR_MEMORIA,
    SPAN_MEMORIA_RECUPERAR,
    crear_trazas,
)
from app.providers.config import CapacidadesProveedor, ModelosProveedor, VocesProveedor
from app.providers.runtime import ProveedorResuelto
from app.services.memoria import ServicioRecuerdos
from tests.fake_provider import ChatReply, FakeProvider
from tests.helpers import DATABASE_URL

CLAVE_OTEL = "sk-memoria-otel-secreta-52"
TEXTO_USUARIO = "texto-privado-memoria-usuario-91c"
TEXTO_ASISTENTE = "respuesta-privada-memoria-vox-73a"
CONTENIDO_RECUERDO = "recuerdo-privado-memoria-perfil-44e"
AUDIO_PRIVADO = b"audio-privado-memoria-marcador-18b"


def config_proveedor(**overrides: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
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
    datos.update(overrides)
    return datos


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
            "proveedor": proveedor or config_proveedor(),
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


def _por_proposito(spans: list[ReadableSpan], proposito: str) -> list[ReadableSpan]:
    return [s for s in spans if attrs(s).get("vox.embeddings.proposito") == proposito]


def test_guardar_recuerdo_con_herramienta_exporta_span_de_embeddings(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    fake.transcriptions.append(TEXTO_USUARIO)
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[
                    {
                        "id": "call_guardar",
                        "name": "recuerdo",
                        "arguments": {"accion": "guardar", "contenido": CONTENIDO_RECUERDO},
                    }
                ],
            ),
            ChatReply(texto=TEXTO_ASISTENTE),
        ]
    )

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(span.name == "execute_tool recuerdo" for span in lista)
                and any(attrs(span).get("vox.embeddings.proposito") == "guardado" for span in lista)
            ),
            "spans de la Herramienta y del embedding de guardado",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    tool = next(span for span in spans if span.name == "execute_tool recuerdo")
    assert es_hijo_de(tool, raiz)

    embeddings_guardado = _por_proposito(spans, "guardado")
    assert len(embeddings_guardado) == 1
    span = embeddings_guardado[0]
    assert span.name == "embeddings text-embedding-3-small"
    assert span.kind is SpanKind.CLIENT
    assert es_hijo_de(span, tool)
    attrs_span = attrs(span)
    assert attrs_span["gen_ai.operation.name"] == "embeddings"
    assert attrs_span["gen_ai.provider.name"] == "openai"
    assert attrs_span["gen_ai.request.model"] == "text-embedding-3-small"
    assert attrs_span["gen_ai.embeddings.dimension.count"] == 1536
    assert attrs_span["gen_ai.usage.input_tokens"] == 1
    assert attrs_span["vox.embeddings.entradas"] == 1
    assert isinstance(attrs_span["vox.embeddings.duracion_ms"], float)
    assert attrs_span["vox.embeddings.duracion_ms"] >= 0
    assert "error.type" not in attrs_span
    assert span.status.status_code is not StatusCode.ERROR
    assert list(span.events) == []


def _guardar_recuerdo_por_extraccion(
    ws: Any,
    client: TestClient,
    fake: FakeProvider,
    perfil: str,
    contenido: str,
) -> None:
    fake.extraction_replies.append({"operaciones": [{"accion": "guardar", "contenido": contenido}]})
    fake.transcriptions.append(f"charla semilla {uuid.uuid4()}")
    fake.chat_replies.append(ChatReply(texto="Entendido."))
    enviar_audio(ws)
    eventos = recibir_hasta(ws, "assistant.done")
    assert eventos[-1]["status"] == "completado"
    esperar(
        lambda: any(
            recuerdo["contenido"] == contenido
            for recuerdo in client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()
        ),
        "Recuerdo guardado por extracción",
    )


def _span_padre(spans: list[ReadableSpan], hijo: ReadableSpan) -> ReadableSpan:
    assert hijo.parent is not None
    return next(span for span in spans if span.context.span_id == hijo.parent.span_id)


def test_recuperacion_vectorial_exporta_search_memory_hijo_del_turno_con_embedding(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        _guardar_recuerdo_por_extraccion(ws, client, fake, perfil, "El Usuario se llama Ana")
        exporter.clear()

        fake.transcriptions.append("¿Cómo me llamo?")
        fake.chat_replies.append(ChatReply(texto="Te llamas Ana."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: any(
                span.name == SPAN_MEMORIA_RECUPERAR
                and attrs(span).get("vox.memory.modo") == "vectorial"
                for span in lista
            ),
            "span search_memory en modo vectorial",
        )

    recuperacion = next(
        span
        for span in spans
        if span.name == SPAN_MEMORIA_RECUPERAR and attrs(span).get("vox.memory.modo") == "vectorial"
    )
    raiz = _span_padre(spans, recuperacion)
    assert raiz.name == "invoke_agent Vox"
    assert es_hijo_de(recuperacion, raiz)
    assert recuperacion.kind is SpanKind.INTERNAL
    attrs_rec = attrs(recuperacion)
    assert attrs_rec["gen_ai.operation.name"] == OPERACION_BUSCAR_MEMORIA == "search_memory"
    assert attrs_rec["gen_ai.memory.store.id"] == perfil
    assert attrs_rec["gen_ai.memory.record.count"] >= 1
    assert attrs_rec["vox.memory.top_k"] == 8
    assert attrs_rec["vox.memory.modo"] == "vectorial"
    assert attrs_rec["vox.memory.fallback"] is False
    assert attrs_rec["vox.memory.inyectados"] == attrs_rec["gen_ai.memory.record.count"]
    assert attrs_rec["vox.memory.inyectados"] >= 1
    assert attrs_rec["vox.memory.resultado"] == "ok"
    assert isinstance(attrs_rec["vox.memory.duracion_ms"], float)
    assert attrs_rec["vox.memory.duracion_ms"] >= 0
    assert "gen_ai.memory.query.text" not in attrs_rec
    assert "gen_ai.memory.records" not in attrs_rec
    assert "error.type" not in attrs_rec
    assert recuperacion.status.status_code is not StatusCode.ERROR
    assert list(recuperacion.events) == []

    embeddings = [
        span
        for span in spans
        if span.name == "embeddings text-embedding-3-small"
        and span.parent is not None
        and span.parent.span_id == recuperacion.context.span_id
    ]
    assert len(embeddings) == 1
    embedding = embeddings[0]
    assert embedding.kind is SpanKind.CLIENT
    assert embedding.context.trace_id == raiz.context.trace_id
    attrs_emb = attrs(embedding)
    assert attrs_emb["gen_ai.operation.name"] == "embeddings"
    assert attrs_emb["gen_ai.request.model"] == "text-embedding-3-small"
    assert attrs_emb["gen_ai.usage.input_tokens"] == 1
    assert attrs_emb["vox.embeddings.proposito"] == "recuperacion"
    assert attrs_emb["vox.embeddings.entradas"] == 1
    assert "error.type" not in attrs_emb
    assert embedding.status.status_code is not StatusCode.ERROR


def test_recuperacion_cae_a_fallback_si_fallan_los_embeddings_y_marca_el_hijo(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        _guardar_recuerdo_por_extraccion(ws, client, fake, perfil, "El Usuario se llama Ana")
        exporter.clear()

        fake.fail_embeddings = True
        fake.transcriptions.append("cuéntame algo")
        fake.chat_replies.append(ChatReply(texto="Hola."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: any(
                span.name == SPAN_MEMORIA_RECUPERAR
                and attrs(span).get("vox.memory.modo") == "fallback"
                for span in lista
            ),
            "span search_memory en modo fallback",
        )

    recuperacion = next(
        span
        for span in spans
        if span.name == SPAN_MEMORIA_RECUPERAR and attrs(span).get("vox.memory.modo") == "fallback"
    )
    raiz = _span_padre(spans, recuperacion)
    assert raiz.name == "invoke_agent Vox"
    attrs_rec = attrs(recuperacion)
    assert attrs_rec["gen_ai.operation.name"] == "search_memory"
    assert attrs_rec["vox.memory.modo"] == "fallback"
    assert attrs_rec["vox.memory.fallback"] is True
    assert attrs_rec["vox.memory.fallback_motivo"] == "embeddings"
    assert attrs_rec["vox.memory.inyectados"] >= 1
    assert attrs_rec["vox.memory.resultado"] == "ok"
    assert attrs_rec["gen_ai.memory.record.count"] == attrs_rec["vox.memory.inyectados"]
    assert "error.type" not in attrs_rec
    assert recuperacion.status.status_code is not StatusCode.ERROR
    assert "El Usuario se llama Ana" not in serializar_spans(spans)

    embeddings = [
        span
        for span in spans
        if span.name == "embeddings text-embedding-3-small"
        and span.parent is not None
        and span.parent.span_id == recuperacion.context.span_id
    ]
    assert len(embeddings) == 1
    attrs_emb = attrs(embeddings[0])
    assert attrs_emb["gen_ai.operation.name"] == "embeddings"
    assert attrs_emb["error.type"] == "proveedor_no_disponible"
    assert embeddings[0].status.status_code is StatusCode.ERROR
    assert "Insufficient balance" not in serializar_spans(spans)
    assert "Embeddings failure" not in serializar_spans(spans)
    assert attrs(raiz)["vox.turn.status"] == "completado"


def test_recuperacion_sin_capacidad_de_embeddings_es_fallback_sin_span_de_embeddings(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    config_custom = config_proveedor(
        preset="custom",
        base_url=fake.base_url,
        capacidades_declaradas={"stt": True, "tts": True, "embeddings": False},
    )
    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil, proveedor=config_custom)
        fake.transcriptions.append("hola")
        fake.chat_replies.append(ChatReply(texto="Hola."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: any(span.name == SPAN_MEMORIA_RECUPERAR for span in lista),
            "span search_memory sin embeddings",
        )

    recuperacion = next(span for span in spans if span.name == SPAN_MEMORIA_RECUPERAR)
    assert es_hijo_de(recuperacion, next(s for s in spans if s.name == "invoke_agent Vox"))
    attrs_rec = attrs(recuperacion)
    assert attrs_rec["vox.memory.modo"] == "fallback"
    assert attrs_rec["vox.memory.fallback"] is True
    assert attrs_rec["vox.memory.fallback_motivo"] == "sin_embeddings"
    assert attrs_rec["gen_ai.memory.record.count"] == 0
    assert attrs_rec["vox.memory.inyectados"] == 0
    assert not any(attrs(span).get("gen_ai.operation.name") == "embeddings" for span in spans)
    assert not fake.peticiones("/v1/embeddings")


def test_recuperacion_que_falla_marca_error_type_en_el_span(
    trazas_memoria: tuple[TracerProvider, InMemorySpanExporter],
) -> None:
    provider, exporter = trazas_memoria
    settings = Settings(database_url=DATABASE_URL, otel_exporter_otlp_endpoint=None)
    trazas = crear_trazas(settings, tracer_provider=provider)
    assert trazas.activo is True
    proveedor = ProveedorResuelto(
        base_url="http://127.0.0.1:9/v1",
        clave="sk-ficticia",
        modelos=ModelosProveedor(
            chat="gpt-4o-mini",
            stt="gpt-4o-mini-transcribe",
            tts="gpt-4o-mini-tts",
            embeddings="text-embedding-3-small",
        ),
        voces=VocesProveedor(es="nova", en="alloy"),
        capacidades=CapacidadesProveedor(
            chat=True, stt=True, tts=True, embeddings=False, busqueda_web_nativa=False
        ),
    )

    def sessionmaker_roto() -> Any:
        raise RuntimeError("base de datos caida")

    servicio = ServicioRecuerdos(
        sessionmaker=cast(async_sessionmaker[AsyncSession], sessionmaker_roto),
        perfil_id=uuid.uuid4(),
        proveedor=proveedor,
        umbral_similitud=0.85,
        top_k=8,
        presupuesto_tokens=600,
        trazas=trazas,
    )
    metricas = MetricasTurno()
    with pytest.raises(RuntimeError):
        asyncio.run(servicio.recuperar("hola", metricas=metricas))

    spans = spans_de(exporter)
    assert len(spans) == 1
    span = spans[0]
    assert span.name == SPAN_MEMORIA_RECUPERAR
    attrs_span = attrs(span)
    assert attrs_span["error.type"] == "error_interno"
    assert attrs_span["vox.memory.modo"] == "fallback"
    assert attrs_span["vox.memory.fallback"] is True
    assert attrs_span["vox.memory.resultado"] == "error"
    assert isinstance(attrs_span["vox.memory.duracion_ms"], float)
    assert span.status.status_code is StatusCode.ERROR
    assert list(span.events) == []


def test_extraccion_en_segundo_plano_es_hija_del_turno_aunque_ya_haya_cerrado(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": CONTENIDO_RECUERDO}]}
    )
    fake.transcriptions.append(TEXTO_USUARIO)
    fake.chat_replies.append(ChatReply(texto=TEXTO_ASISTENTE))

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        turno_id = eventos[0]["turno_id"]
        conversacion_id = eventos[0]["conversacion_id"]
        esperar(
            lambda: len(client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()) == 1,
            "Recuerdo aplicado por la extracción",
        )
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(span.name == "vox.memory.extract" for span in lista)
                and any(
                    attrs(span).get("vox.embeddings.proposito") == "extraccion" for span in lista
                )
            ),
            "span de extracción y su embedding",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    extraccion = next(span for span in spans if span.name == "vox.memory.extract")
    assert extraccion.context.trace_id == raiz.context.trace_id
    assert es_hijo_de(extraccion, raiz)
    assert raiz.end_time is not None and extraccion.end_time is not None
    assert extraccion.end_time > raiz.end_time
    attrs_ext = attrs(extraccion)
    assert attrs_ext["gen_ai.conversation.id"] == conversacion_id
    assert attrs_ext["vox.turno_id"] == turno_id
    assert attrs_ext["vox.memory.altas"] == 1
    assert attrs_ext["vox.memory.actualizaciones"] == 0
    assert attrs_ext["vox.memory.bajas"] == 0
    assert isinstance(attrs_ext["vox.memory.duracion_ms"], float)
    assert attrs_ext["vox.memory.duracion_ms"] >= 0
    assert "error.type" not in attrs_ext
    assert extraccion.status.status_code is not StatusCode.ERROR
    assert extraccion.kind is SpanKind.INTERNAL
    assert list(extraccion.events) == []

    llamadas = [
        span
        for span in spans
        if span.name == "chat gpt-4o-mini"
        and span.parent is not None
        and span.parent.span_id == extraccion.context.span_id
    ]
    assert len(llamadas) == 1
    llamada = llamadas[0]
    assert llamada.kind is SpanKind.CLIENT
    attrs_llamada = attrs(llamada)
    assert attrs_llamada["vox.llm.operacion"] == "extraccion"
    assert attrs_llamada["gen_ai.operation.name"] == "chat"
    assert attrs_llamada["gen_ai.output.type"] == "json"
    assert "gen_ai.request.stream" not in attrs_llamada
    assert attrs_llamada["gen_ai.usage.input_tokens"] == 11
    assert attrs_llamada["gen_ai.usage.output_tokens"] == 7
    assert "error.type" not in attrs_llamada

    embeddings = [
        span
        for span in spans
        if span.name == "embeddings text-embedding-3-small"
        and span.parent is not None
        and span.parent.span_id == extraccion.context.span_id
    ]
    assert len(embeddings) == 1
    attrs_emb = attrs(embeddings[0])
    assert attrs_emb["vox.embeddings.proposito"] == "extraccion"
    assert attrs_emb["gen_ai.usage.input_tokens"] == 1
    assert "error.type" not in attrs_emb
    assert CONTENIDO_RECUERDO not in serializar_spans(spans)


def test_extraccion_fallida_marca_error_type_sin_romper_el_turno(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    fake.extraction_mode = "500"
    fake.transcriptions.append(TEXTO_USUARIO)
    fake.chat_replies.append(ChatReply(texto=TEXTO_ASISTENTE))

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        spans = esperar_spans(
            exporter,
            lambda lista: any(span.name == "vox.memory.extract" for span in lista),
            "span de extracción fallida",
        )

    raiz = next(span for span in spans if span.name == "invoke_agent Vox")
    extraccion = next(span for span in spans if span.name == "vox.memory.extract")
    assert es_hijo_de(extraccion, raiz)
    attrs_ext = attrs(extraccion)
    assert attrs_ext["error.type"] == "proveedor_no_disponible"
    assert attrs_ext["vox.memory.altas"] == 0
    assert attrs_ext["vox.memory.actualizaciones"] == 0
    assert attrs_ext["vox.memory.bajas"] == 0
    assert isinstance(attrs_ext["vox.memory.duracion_ms"], float)
    assert extraccion.status.status_code is StatusCode.ERROR
    assert list(extraccion.events) == []
    assert attrs(raiz)["vox.turn.status"] == "completado"
    assert "error.type" not in attrs(raiz)

    llamada = next(
        span
        for span in spans
        if span.name == "chat gpt-4o-mini"
        and span.parent is not None
        and span.parent.span_id == extraccion.context.span_id
    )
    assert attrs(llamada)["vox.llm.operacion"] == "extraccion"
    assert attrs(llamada)["error.type"] == "proveedor_no_disponible"
    assert llamada.status.status_code is StatusCode.ERROR
    serializado = serializar_spans(spans)
    assert "Internal error" not in serializado
    assert TEXTO_USUARIO not in serializado
    assert TEXTO_ASISTENTE not in serializado


def test_extraccion_cuenta_altas_actualizaciones_y_bajas_aplicadas(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        fake.extraction_replies.append(
            {
                "operaciones": [
                    {"accion": "guardar", "contenido": "Vive en Madrid"},
                    {"accion": "guardar", "contenido": "Le gusta el café"},
                ]
            }
        )
        fake.transcriptions.append("vivo en Madrid y me gusta el café")
        fake.chat_replies.append(ChatReply(texto="Anotado."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        esperar(
            lambda: len(client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()) == 2,
            "dos Recuerdos semilla",
        )
        recuerdos = client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()
        por_contenido = {recuerdo["contenido"]: recuerdo["id"] for recuerdo in recuerdos}
        exporter.clear()

        fake.extraction_replies.append(
            {
                "operaciones": [
                    {"accion": "guardar", "contenido": "Trabaja en Valencia"},
                    {
                        "accion": "actualizar",
                        "id": por_contenido["Vive en Madrid"],
                        "contenido": "Vive en Córdoba",
                    },
                    {"accion": "olvidar", "id": por_contenido["Le gusta el café"]},
                ]
            }
        )
        fake.transcriptions.append("me mudé a Córdoba y ya no tomo café")
        fake.chat_replies.append(ChatReply(texto="Entendido."))
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        esperar(
            lambda: (
                sorted(
                    recuerdo["contenido"]
                    for recuerdo in client.get(
                        "/api/memories", headers={"X-Vox-Profile": perfil}
                    ).json()
                )
                == ["Trabaja en Valencia", "Vive en Córdoba"]
            ),
            "operaciones aplicadas en la Memoria",
        )
        spans = esperar_spans(
            exporter,
            lambda lista: any(span.name == "vox.memory.extract" for span in lista),
            "span de extracción con altas, actualizaciones y bajas",
        )

    extraccion = next(span for span in spans if span.name == "vox.memory.extract")
    attrs_ext = attrs(extraccion)
    assert attrs_ext["vox.memory.altas"] == 1
    assert attrs_ext["vox.memory.actualizaciones"] == 1
    assert attrs_ext["vox.memory.bajas"] == 1
    assert "error.type" not in attrs_ext
    serializado = serializar_spans(spans)
    for privado in ("Trabaja en Valencia", "Vive en Córdoba", "Le gusta el café", "Vive en Madrid"):
        assert privado not in serializado


def test_privacidad_recursiva_de_todos_los_spans_con_memoria_y_herramienta(
    fake: FakeProvider, trazas_memoria: tuple[TracerProvider, InMemorySpanExporter]
) -> None:
    provider, exporter = trazas_memoria
    perfil = str(uuid.uuid4())
    segundo_recuerdo = "segundo-recuerdo-privado-memoria-6d1"
    fake.transcriptions.append(TEXTO_USUARIO)
    fake.chat_replies.extend(
        [
            ChatReply(
                texto="",
                tool_calls=[
                    {
                        "id": "call_guardar",
                        "name": "recuerdo",
                        "arguments": {"accion": "guardar", "contenido": CONTENIDO_RECUERDO},
                    }
                ],
            ),
            ChatReply(texto=TEXTO_ASISTENTE),
        ]
    )
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": segundo_recuerdo}]}
    )

    with cliente_ws(fake, provider) as client, client.websocket_connect("/ws/conversation") as ws:
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        esperar(
            lambda: len(client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()) == 2,
            "Recuerdos guardados por Herramienta y extracción",
        )
        spans = esperar_spans(
            exporter,
            lambda lista: (
                any(span.name == "vox.memory.extract" for span in lista)
                and any(span.name == "execute_tool recuerdo" for span in lista)
                and any(span.name == SPAN_MEMORIA_RECUPERAR for span in lista)
            ),
            "todos los spans del Turno con Memoria y Herramienta",
        )

    nombres = {span.name for span in spans}
    assert {
        "invoke_agent Vox",
        "vox.stt.transcribe",
        SPAN_MEMORIA_RECUPERAR,
        "embeddings text-embedding-3-small",
        "execute_tool recuerdo",
        "vox.memory.extract",
        "vox.tts.synthesize",
    } <= nombres
    assert all(span.context.trace_id == spans[0].context.trace_id for span in spans)
    # La recuperación de un Perfil vacío consulta embeddings y cae a fallback por vacío;
    # el guardado por Herramienta y el de extracción también dejan su span de embeddings.
    propositos = sorted(
        str(attrs(span).get("vox.embeddings.proposito"))
        for span in spans
        if attrs(span).get("gen_ai.operation.name") == "embeddings"
    )
    assert propositos == ["extraccion", "guardado", "recuperacion"]

    vector_guardado = FakeProvider._vector_determinista(CONTENIDO_RECUERDO, 1536)
    vector_extraido = FakeProvider._vector_determinista(segundo_recuerdo, 1536)
    audio_b64 = base64.b64encode(AUDIO_PRIVADO).decode("ascii")
    serializado = serializar_spans(spans)
    for privado in (
        CLAVE_OTEL,
        TEXTO_USUARIO,
        TEXTO_ASISTENTE,
        CONTENIDO_RECUERDO,
        segundo_recuerdo,
        AUDIO_PRIVADO.decode("ascii"),
        audio_b64,
        json.dumps(vector_guardado),
        repr(vector_guardado[0]),
        repr(vector_guardado[1]),
        json.dumps(vector_extraido),
        repr(vector_extraido[0]),
        "Internal error",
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
        "gen_ai.memory.query.text",
        "gen_ai.memory.records",
        "gen_ai.retrieval.query.text",
        "gen_ai.retrieval.documents",
    }
    for span in spans:
        assert set(attrs(span)).isdisjoint(claves_prohibidas), span.name
        assert list(span.events) == [], span.name
        assert span.status.description is None, span.name
        for privado in (TEXTO_USUARIO, TEXTO_ASISTENTE, CONTENIDO_RECUERDO, CLAVE_OTEL):
            assert privado not in span.name


def test_memoria_es_noop_sin_endpoint_ni_proveedor_y_el_turno_funciona(
    fake: FakeProvider,
) -> None:
    perfil = str(uuid.uuid4())
    fake.extraction_replies.append(
        {"operaciones": [{"accion": "guardar", "contenido": CONTENIDO_RECUERDO}]}
    )
    fake.transcriptions.append(TEXTO_USUARIO)
    fake.chat_replies.append(ChatReply(texto=TEXTO_ASISTENTE))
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
        iniciar_sesion(ws, perfil_id=perfil)
        enviar_audio(ws)
        eventos = recibir_hasta(ws, "assistant.done")
        assert eventos[-1]["status"] == "completado"
        esperar(
            lambda: len(client.get("/api/memories", headers={"X-Vox-Profile": perfil}).json()) == 1,
            "Recuerdo guardado con trazas no-op",
        )
    assert app.state.trazas.activo is False
