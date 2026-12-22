"""Serializador OTLP JSON sanitizado para trazas de ejemplo de Vox.

Convierte spans del SDK de OpenTelemetry al sobre OTLP JSON
(`resourceSpans` → `scopeSpans` → `spans`) con los campos
`traceId`, `spanId`, `parentSpanId`, `name`, `kind`, `startTimeUnixNano`,
`endTimeUnixNano`, `attributes` y `status`.

La sanitización es por lista blanca: solo se copian los atributos `gen_ai.*`,
`vox.*` y `error.type` documentados en el ADR 0009; nunca se exportan eventos,
descripciones de estado, mensajes de excepción, textos, Recuerdos, audio, vectores
ni Clave. Los atributos del resource se limitan a `service.name` y `service.version`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

CLAVES_GENAI_PERMITIDAS: frozenset[str] = frozenset(
    {
        "gen_ai.agent.name",
        "gen_ai.conversation.id",
        "gen_ai.embeddings.dimension.count",
        "gen_ai.memory.record.count",
        "gen_ai.memory.store.id",
        "gen_ai.operation.name",
        "gen_ai.output.type",
        "gen_ai.provider.name",
        "gen_ai.request.model",
        "gen_ai.request.stream",
        "gen_ai.response.finish_reasons",
        "gen_ai.response.model",
        "gen_ai.tool.call.id",
        "gen_ai.tool.name",
        "gen_ai.tool.type",
        "gen_ai.usage.input_tokens",
        "gen_ai.usage.output_tokens",
    }
)
CLAVES_VOX_PERMITIDAS: frozenset[str] = frozenset(
    {
        "vox.embeddings.duracion_ms",
        "vox.embeddings.entradas",
        "vox.embeddings.proposito",
        "vox.idioma",
        "vox.llm.operacion",
        "vox.memory.actualizaciones",
        "vox.memory.altas",
        "vox.memory.bajas",
        "vox.memory.duracion_ms",
        "vox.memory.fallback",
        "vox.memory.fallback_motivo",
        "vox.memory.inyectados",
        "vox.memory.modo",
        "vox.memory.resultado",
        "vox.memory.top_k",
        "vox.stt.audio_bytes",
        "vox.stt.duracion_ms",
        "vox.stt.idioma",
        "vox.stt.mime",
        "vox.stt.modelo",
        "vox.tool.duracion_ms",
        "vox.tool.ok",
        "vox.tts.audio_bytes",
        "vox.tts.caracteres",
        "vox.tts.duracion_ms",
        "vox.tts.idioma",
        "vox.tts.modelo",
        "vox.tts.voz",
        "vox.turn.status",
        "vox.turno_id",
    }
)
CLAVES_ERROR_PERMITIDAS: frozenset[str] = frozenset({"error.type"})
CLAVES_PERMITIDAS: frozenset[str] = (
    CLAVES_GENAI_PERMITIDAS | CLAVES_VOX_PERMITIDAS | CLAVES_ERROR_PERMITIDAS
)
RESOURCE_PERMITIDAS: frozenset[str] = frozenset({"service.name", "service.version"})

# El SDK enumera SpanKind como INTERNAL=0..CONSUMER=4 y OTLP como UNSPECIFIED=0,
# INTERNAL=1..CONSUMER=5: el mapeo es +1. StatusCode del SDK (UNSET=0, OK=1, ERROR=2)
# coincide con los valores de OTLP.
_OTLP_SPAN_KIND_OFFSET = 1


def _valor_otlp(valor: Any) -> dict[str, Any] | None:
    if isinstance(valor, bool):
        return {"boolValue": valor}
    if isinstance(valor, int):
        return {"intValue": str(valor)}
    if isinstance(valor, float):
        return {"doubleValue": valor}
    if isinstance(valor, str):
        return {"stringValue": valor}
    if isinstance(valor, (list, tuple)):
        valores = [
            convertido for elemento in valor if (convertido := _valor_otlp(elemento)) is not None
        ]
        return {"arrayValue": {"values": valores}}
    return None


def _atributos_otlp(
    atributos: Mapping[str, Any], *, permitidas: frozenset[str]
) -> list[dict[str, Any]]:
    resultado: list[dict[str, Any]] = []
    for clave in sorted(atributos):
        if clave not in permitidas:
            continue
        valor = atributos[clave]
        convertido = _valor_otlp(valor)
        if convertido is None:
            continue
        resultado.append({"key": clave, "value": convertido})
    return resultado


def _id_hex(valor: int, longitud: int) -> str:
    return f"{valor:0{longitud}x}"


def _span_otlp(span: Any) -> dict[str, Any]:
    atributos = dict(getattr(span, "attributes", None) or {})
    documento: dict[str, Any] = {
        "traceId": _id_hex(int(span.context.trace_id), 32),
        "spanId": _id_hex(int(span.context.span_id), 16),
        "name": str(span.name),
        "kind": int(span.kind.value) + _OTLP_SPAN_KIND_OFFSET,
        "startTimeUnixNano": str(int(span.start_time)),
        "endTimeUnixNano": str(int(span.end_time)),
        "attributes": _atributos_otlp(atributos, permitidas=CLAVES_PERMITIDAS),
        "status": {"code": int(span.status.status_code.value)},
    }
    padre = getattr(span, "parent", None)
    if padre is not None:
        documento["parentSpanId"] = _id_hex(int(padre.span_id), 16)
    return documento


def otlp_json_de_spans(spans: Sequence[Any]) -> dict[str, Any]:
    """Devuelve el sobre OTLP JSON sanitizado de los spans finalizados indicados."""
    ordenados = sorted(
        spans,
        key=lambda span: (
            int(span.start_time or 0),
            int(span.end_time or 0),
            str(span.name),
            _id_hex(int(span.context.span_id), 16),
        ),
    )
    if not ordenados:
        return {"resourceSpans": []}
    primero = ordenados[0]
    recurso = dict(getattr(primero.resource, "attributes", None) or {})
    scope = getattr(primero, "instrumentation_scope", None)
    scope_documento: dict[str, Any] = {
        "name": str(getattr(scope, "name", "") or "vox"),
    }
    version = getattr(scope, "version", None)
    if version:
        scope_documento["version"] = str(version)
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": _atributos_otlp(recurso, permitidas=RESOURCE_PERMITIDAS)
                },
                "scopeSpans": [
                    {
                        "scope": scope_documento,
                        "spans": [_span_otlp(span) for span in ordenados],
                    }
                ],
            }
        ]
    }


__all__ = [
    "CLAVES_GENAI_PERMITIDAS",
    "CLAVES_PERMITIDAS",
    "CLAVES_VOX_PERMITIDAS",
    "RESOURCE_PERMITIDAS",
    "otlp_json_de_spans",
]
