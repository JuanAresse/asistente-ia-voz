"""Validación de la traza OTel de ejemplo sanitizada (JSON OTLP + captura PNG)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("opentelemetry.sdk", reason="extra [otel] no instalado")

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from opentelemetry.trace import Status, StatusCode

from evals.otlp_json import CLAVES_PERMITIDAS, RESOURCE_PERMITIDAS, otlp_json_de_spans
from evals.traza_ejemplo import (
    AUDIO_EJEMPLO,
    CLAVE_FICTICIA,
    RECUERDO_EXTRACCION,
    RECUERDO_HERRAMIENTA,
    RECUERDO_SEMILLA,
    TEXTO_ASISTENTE_EJEMPLO,
    TEXTO_ASISTENTE_SEMILLA,
    TEXTO_USUARIO_EJEMPLO,
    TEXTO_USUARIO_SEMILLA,
)
from tests.fake_provider import FakeProvider

RAIZ = Path(__file__).resolve().parents[2]
RUTA_JSON = RAIZ / "docs" / "observabilidad" / "traza-ejemplo.json"
RUTA_PNG = RAIZ / "docs" / "observabilidad" / "traza-ejemplo.png"

CLAVES_PROHIBIDAS = {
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


def _cargar_traza() -> dict[str, Any]:
    datos: dict[str, Any] = json.loads(RUTA_JSON.read_text(encoding="utf-8"))
    return datos


def _decodificar_valor(valor: dict[str, Any]) -> Any:
    if "stringValue" in valor:
        return valor["stringValue"]
    if "intValue" in valor:
        return int(valor["intValue"])
    if "doubleValue" in valor:
        return float(valor["doubleValue"])
    if "boolValue" in valor:
        return bool(valor["boolValue"])
    if "arrayValue" in valor:
        return [_decodificar_valor(item) for item in valor["arrayValue"].get("values", [])]
    raise AssertionError(f"Valor OTLP desconocido: {valor}")


def _atributos(lista: list[dict[str, Any]]) -> dict[str, Any]:
    return {item["key"]: _decodificar_valor(item["value"]) for item in lista}


def _spans(documento: dict[str, Any]) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = documento["resourceSpans"][0]["scopeSpans"][0]["spans"]
    return spans


def test_traza_ejemplo_json_es_otlp_valido_con_un_solo_trace_y_arbol_completo() -> None:
    documento = _cargar_traza()
    assert list(documento) == ["resourceSpans"]
    resource_spans = documento["resourceSpans"]
    assert len(resource_spans) == 1
    resource = resource_spans[0]["resource"]
    attrs_resource = _atributos(resource["attributes"])
    assert attrs_resource == {"service.name": "vox-backend", "service.version": "0.1.0"}
    assert {item["key"] for item in resource["attributes"]} <= RESOURCE_PERMITIDAS

    scope_spans = resource_spans[0]["scopeSpans"]
    assert len(scope_spans) == 1
    scope = scope_spans[0]["scope"]
    assert scope["name"] == "vox"
    assert scope["version"] == "0.1.0"

    spans = scope_spans[0]["spans"]
    assert len(spans) >= 12
    ids = {span["spanId"] for span in spans}
    assert len(ids) == len(spans)
    trace_id = spans[0]["traceId"]
    assert len(trace_id) == 32
    assert all(span["traceId"] == trace_id for span in spans)

    raices = [span for span in spans if "parentSpanId" not in span]
    assert len(raices) == 1
    raiz = raices[0]
    assert raiz["name"] == "invoke_agent Vox"
    assert raiz["kind"] == 1  # SPAN_KIND_INTERNAL
    attrs_raiz = _atributos(raiz["attributes"])
    assert attrs_raiz["gen_ai.operation.name"] == "invoke_agent"
    assert attrs_raiz["vox.turn.status"] == "completado"
    assert attrs_raiz["gen_ai.conversation.id"]
    assert attrs_raiz["vox.turno_id"]

    por_id = {span["spanId"]: span for span in spans}
    for span in spans:
        assert len(span["spanId"]) == 16
        assert "events" not in span
        assert "message" not in span["status"]
        assert isinstance(span["kind"], int) and 1 <= span["kind"] <= 5
        assert span["startTimeUnixNano"].isdigit()
        assert span["endTimeUnixNano"].isdigit()
        assert int(span["endTimeUnixNano"]) >= int(span["startTimeUnixNano"])
        if span is not raiz:
            assert span["parentSpanId"] in ids
        attrs = _atributos(span["attributes"])
        assert set(attrs) <= CLAVES_PERMITIDAS, (span["name"], set(attrs) - CLAVES_PERMITIDAS)
        assert set(attrs).isdisjoint(CLAVES_PROHIBIDAS)
        assert "error.type" not in attrs
        assert span["status"]["code"] in (0, 1)

    por_nombre: dict[str, list[dict[str, Any]]] = {}
    for span in spans:
        por_nombre.setdefault(span["name"], []).append(span)

    assert len(por_nombre["vox.stt.transcribe"]) == 1
    assert len(por_nombre["vox.tts.synthesize"]) == 2
    assert len(por_nombre["execute_tool recuerdo"]) == 1
    assert len(por_nombre["execute_tool hora_fecha"]) == 1
    assert len(por_nombre["chat gpt-4o-mini"]) == 3

    recuperacion = por_nombre["search_memory"][0]
    assert recuperacion["kind"] == 1
    assert recuperacion["parentSpanId"] == raiz["spanId"]
    attrs_rec = _atributos(recuperacion["attributes"])
    assert attrs_rec["gen_ai.operation.name"] == "search_memory"
    assert attrs_rec["gen_ai.memory.store.id"]
    assert attrs_rec["vox.memory.modo"] == "vectorial"
    assert attrs_rec["vox.memory.fallback"] is False
    assert attrs_rec["vox.memory.resultado"] == "ok"
    assert attrs_rec["vox.memory.top_k"] == 8
    assert attrs_rec["gen_ai.memory.record.count"] >= 1
    assert attrs_rec["vox.memory.inyectados"] == attrs_rec["gen_ai.memory.record.count"]
    assert "fallback_motivo" not in json.dumps(attrs_rec)

    tool_recuerdo = por_nombre["execute_tool recuerdo"][0]
    assert tool_recuerdo["parentSpanId"] == raiz["spanId"]
    assert _atributos(tool_recuerdo["attributes"])["vox.tool.ok"] is True
    tool_hora = por_nombre["execute_tool hora_fecha"][0]
    assert tool_hora["parentSpanId"] == raiz["spanId"]
    assert _atributos(tool_hora["attributes"])["vox.tool.ok"] is True

    extraccion = por_nombre["vox.memory.extract"][0]
    assert extraccion["kind"] == 1
    assert extraccion["parentSpanId"] == raiz["spanId"]
    assert int(extraccion["endTimeUnixNano"]) > int(raiz["endTimeUnixNano"])
    attrs_ext = _atributos(extraccion["attributes"])
    assert attrs_ext["vox.memory.altas"] >= 1
    assert attrs_ext["vox.memory.actualizaciones"] == 0
    assert attrs_ext["vox.memory.bajas"] == 0
    assert attrs_ext["vox.turno_id"] == attrs_raiz["vox.turno_id"]
    assert attrs_ext["gen_ai.conversation.id"] == attrs_raiz["gen_ai.conversation.id"]

    chat_extraccion = [
        span
        for span in por_nombre["chat gpt-4o-mini"]
        if _atributos(span["attributes"]).get("vox.llm.operacion") == "extraccion"
    ]
    assert len(chat_extraccion) == 1
    assert chat_extraccion[0]["parentSpanId"] == extraccion["spanId"]
    assert _atributos(chat_extraccion[0]["attributes"])["gen_ai.output.type"] == "json"

    chats_principales = [
        span
        for span in por_nombre["chat gpt-4o-mini"]
        if _atributos(span["attributes"]).get("vox.llm.operacion") == "chat"
    ]
    assert len(chats_principales) == 2
    assert all(span["parentSpanId"] == raiz["spanId"] for span in chats_principales)

    embeddings = por_nombre["embeddings text-embedding-3-small"]
    assert len(embeddings) == 3
    por_padre_y_proposito = {
        (
            span["parentSpanId"],
            _atributos(span["attributes"])["vox.embeddings.proposito"],
        )
        for span in embeddings
    }
    assert (recuperacion["spanId"], "recuperacion") in por_padre_y_proposito
    assert (tool_recuerdo["spanId"], "guardado") in por_padre_y_proposito
    assert (extraccion["spanId"], "extraccion") in por_padre_y_proposito
    for span in embeddings:
        attrs_emb = _atributos(span["attributes"])
        assert span["kind"] == 3  # SPAN_KIND_CLIENT
        assert attrs_emb["gen_ai.operation.name"] == "embeddings"
        assert attrs_emb["gen_ai.request.model"] == "text-embedding-3-small"
        assert attrs_emb["gen_ai.embeddings.dimension.count"] == 1536
        assert attrs_emb["gen_ai.usage.input_tokens"] >= 1
    assert all(span["parentSpanId"] in por_id for span in embeddings)


def test_traza_ejemplo_no_contiene_textos_recuerdos_audio_vectores_ni_clave() -> None:
    texto = RUTA_JSON.read_text(encoding="utf-8")
    documento = _cargar_traza()
    audio_b64 = base64.b64encode(AUDIO_EJEMPLO).decode("ascii")
    vectores: list[list[float]] = []
    for contenido in (
        TEXTO_USUARIO_EJEMPLO,
        RECUERDO_SEMILLA,
        RECUERDO_HERRAMIENTA,
        RECUERDO_EXTRACCION,
    ):
        vectores.append(FakeProvider._vector_determinista(contenido, 1536))
    for privado in (
        CLAVE_FICTICIA,
        TEXTO_USUARIO_SEMILLA,
        TEXTO_ASISTENTE_SEMILLA,
        TEXTO_USUARIO_EJEMPLO,
        TEXTO_ASISTENTE_EJEMPLO,
        RECUERDO_SEMILLA,
        RECUERDO_HERRAMIENTA,
        RECUERDO_EXTRACCION,
        AUDIO_EJEMPLO.decode("ascii"),
        audio_b64,
        "Internal error",
        "Incorrect API key",
    ):
        assert privado not in texto, f"Contenido sensible en la traza: {privado}"
    for vector in vectores:
        assert json.dumps(vector) not in texto
        assert repr(vector[0]) not in texto
        assert repr(vector[1]) not in texto
    claves_base = {
        "traceId",
        "spanId",
        "name",
        "kind",
        "startTimeUnixNano",
        "endTimeUnixNano",
        "attributes",
        "status",
    }
    for span in _spans(documento):
        assert set(span) in (claves_base, claves_base | {"parentSpanId"})
        assert all(
            termino not in span["name"]
            for termino in (
                CLAVE_FICTICIA,
                TEXTO_USUARIO_EJEMPLO,
                TEXTO_ASISTENTE_EJEMPLO,
                RECUERDO_HERRAMIENTA,
                RECUERDO_EXTRACCION,
            )
        )


def test_traza_ejemplo_png_existe_es_legible_y_supera_10kb() -> None:
    assert RUTA_PNG.exists(), "Falta docs/observabilidad/traza-ejemplo.png"
    datos = RUTA_PNG.read_bytes()
    assert len(datos) > 10_000
    assert datos[:8] == b"\x89PNG\r\n\x1a\n"
    ancho = int.from_bytes(datos[16:20], "big")
    alto = int.from_bytes(datos[20:24], "big")
    assert ancho >= 1000, f"PNG demasiado estrecho: {ancho}px"
    assert alto >= 900, f"PNG demasiado bajo: {alto}px"


def test_serializador_otlp_sanitiza_atributos_eventos_y_estado() -> None:
    exporter = InMemorySpanExporter()
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": "vox-sanitizado",
                "service.version": "9.9",
                "telemetry.sdk.name": "no-debe-salir",
            }
        )
    )
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    try:
        tracer = provider.get_tracer("vox", "9.9")
        with tracer.start_as_current_span(
            "span-prueba",
            attributes={
                "vox.turno_id": "turno-1",
                "gen_ai.request.model": "gpt-4o-mini",
                "gen_ai.usage.input_tokens": 11,
                "gen_ai.response.finish_reasons": ["stop"],
                "gen_ai.input.messages": "texto-secreto",
                "gen_ai.memory.query.text": "recuerdo-secreto",
                "vox.atributo.no.documentado": "no-debe-salir",
            },
        ) as span:
            span.add_event("evento-secreto", {"detalle": "no-debe-salir"})
            span.set_status(Status(StatusCode.ERROR, "descripcion-secreta"))
    finally:
        provider.shutdown()

    documento = otlp_json_de_spans(exporter.get_finished_spans())
    serializado = json.dumps(documento, ensure_ascii=False)
    for prohibido in (
        "texto-secreto",
        "recuerdo-secreto",
        "no-debe-salir",
        "descripcion-secreta",
        "evento-secreto",
        "vox.atributo.no.documentado",
        "telemetry.sdk.name",
    ):
        assert prohibido not in serializado

    resource = documento["resourceSpans"][0]["resource"]
    assert _atributos(resource["attributes"]) == {
        "service.name": "vox-sanitizado",
        "service.version": "9.9",
    }
    span_doc = documento["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert "events" not in span_doc
    assert "message" not in span_doc["status"]
    assert span_doc["status"] == {"code": 2}
    attrs = _atributos(span_doc["attributes"])
    assert attrs == {
        "gen_ai.request.model": "gpt-4o-mini",
        "gen_ai.response.finish_reasons": ["stop"],
        "gen_ai.usage.input_tokens": 11,
        "vox.turno_id": "turno-1",
    }
    assert otlp_json_de_spans([]) == {"resourceSpans": []}
