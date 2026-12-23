"""Trazas OpenTelemetry GenAI opt-in del Turno.

Convenciones verificadas contra semconv-genai v0.1.0 (2026-11-21):
https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0

- `gen_ai.invoke_agent.internal` (v0.1.0 `model/gen-ai/spans.yaml`): span raíz
  `invoke_agent Vox`.
- `gen_ai.client.inference`: un span `chat {model}` por llamada al modelo.
- `gen_ai.execute_tool`: un span `execute_tool {herramienta}` por Herramienta.
- `gen_ai.client.embeddings`: un span `embeddings {model}` por llamada de embeddings
  (`gen_ai.operation.name=embeddings`, modelo, dimensión y tokens de entrada).
- `gen_ai.memory.client`: un span `search_memory` para la recuperación de Recuerdos
  (`gen_ai.operation.name=search_memory`, store y record count; kind INTERNAL permitido
  para sistemas de memoria en el mismo proceso).

Huecos de v0.1.0: no define operación ni span para transcripción (STT) ni para
síntesis de voz (TTS). `gen_ai.operation.name=user_speech` describe la captura de
voz del Usuario y `realtime_inference` la inferencia bidireccional en tiempo real,
no una llamada batch de STT o TTS. Por eso STT y TTS usan spans propios estables
(`vox.stt.transcribe`, `vox.tts.synthesize`) con atributos `vox.*`, sin inventar
valores de `gen_ai.operation.name`. Tampoco cubre la extracción/consolidación de
Recuerdos en segundo plano (`vox.memory.extract`), el fallback/inyección/top-k de
la recuperación (atributos `vox.memory.*`), ni la interrupción del Turno. El tag
v0.1.0 no publica schema URL (su README dice TODO) y depende de semconv 1.45.0.

Privacidad por defecto: nunca se registran textos de conversación, Recuerdos,
audio, vectores, Clave ni mensajes de excepciones; `record_exception` se desactiva
siempre. Solo se registran metadatos, longitudes, tokens y códigos de error.
La fachada aplica una lista blanca explícita (`ATRIBUTOS_PERMITIDOS`) antes de
llamar al SDK: cualquier atributo `gen_ai.*`, `vox.*` o de otro prefijo que no
esté documentado en ADR 0009 se descarta (incluidos los de contenido opt-in como
`gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`
o `gen_ai.tool.definitions`), aunque un emisor futuro lo pase.

El extra `[otel]` es opcional: sin endpoint OTLP configurado, con
`OTEL_SDK_DISABLED=true` o sin el SDK instalado, `crear_trazas` devuelve un trazador
no-op sin importar OpenTelemetry.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from app.config import Settings
from app.logging import log_event

if TYPE_CHECKING:
    from opentelemetry.sdk.trace import TracerProvider

TipoSpan = Literal["interno", "cliente"]

SPAN_TURNO = "invoke_agent Vox"
SPAN_STT = "vox.stt.transcribe"
SPAN_TTS = "vox.tts.synthesize"

OPERACION_TURNO = "invoke_agent"
OPERACION_CHAT = "chat"
OPERACION_HERRAMIENTA = "execute_tool"
OPERACION_EMBEDDINGS = "embeddings"
OPERACION_BUSCAR_MEMORIA = "search_memory"

SPAN_MEMORIA_RECUPERAR = "search_memory"
SPAN_MEMORIA_EXTRAER = "vox.memory.extract"

# Lista blanca explicita de atributos documentados en docs/adr/0009-otel-genai-opt-in.md
# y docs/observabilidad.md. Debe mantenerse alineada con evals/otlp_json.py.
ATRIBUTOS_GENAI_PERMITIDOS: frozenset[str] = frozenset(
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
ATRIBUTOS_VOX_PERMITIDOS: frozenset[str] = frozenset(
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
ATRIBUTOS_ERROR_PERMITIDOS: frozenset[str] = frozenset({"error.type"})
ATRIBUTOS_PERMITIDOS: frozenset[str] = (
    ATRIBUTOS_GENAI_PERMITIDOS | ATRIBUTOS_VOX_PERMITIDOS | ATRIBUTOS_ERROR_PERMITIDOS
)


@dataclass(frozen=True)
class _Otel:
    trace: Any
    span_kind: Any
    status: Any
    status_code: Any


def _cargar_otel() -> _Otel | None:
    """Importa solo la API de trazas (sin SDK) cuando el extra está disponible."""
    try:
        from opentelemetry import trace as trace_api
    except ImportError:
        return None
    return _Otel(
        trace=trace_api,
        span_kind=trace_api.SpanKind,
        status=trace_api.Status,
        status_code=trace_api.StatusCode,
    )


def _solo_definidos(atributos: Mapping[str, Any] | None) -> dict[str, Any]:
    if not atributos:
        return {}
    return {
        clave: valor
        for clave, valor in atributos.items()
        if valor is not None and clave in ATRIBUTOS_PERMITIDOS
    }


class SpanVox:
    """Span activo (o no-op) con operaciones acotadas a metadatos."""

    def __init__(
        self,
        span: Any | None = None,
        *,
        otel: _Otel | None = None,
        inicio: float | None = None,
    ) -> None:
        self._span = span
        self._otel = otel
        self._inicio = time.monotonic() if inicio is None else inicio
        self._terminado = False
        self.estado_turno: str | None = None

    @property
    def activo(self) -> bool:
        return self._span is not None

    def poner(self, clave: str, valor: Any) -> None:
        if clave not in ATRIBUTOS_PERMITIDOS or valor is None:
            return
        if clave == "vox.turn.status" and isinstance(valor, str):
            self.estado_turno = valor
        if self._span is not None:
            self._span.set_attribute(clave, valor)

    def poner_si(self, clave: str, valor: Any) -> None:
        if valor is not None:
            self.poner(clave, valor)

    def poner_duracion(self, clave: str, *, inicio: float | None = None) -> None:
        base = self._inicio if inicio is None else inicio
        self.poner(clave, round((time.monotonic() - base) * 1000, 3))

    def marcar_error(self, error_type: str) -> None:
        self.poner("error.type", error_type)
        if self._span is not None and self._otel is not None:
            self._span.set_status(self._otel.status(self._otel.status_code.ERROR))

    def terminar(self) -> None:
        if self._span is not None and not self._terminado:
            self._terminado = True
            self._span.end()


class Trazas:
    """Fachada de trazas: crea spans hijos del contexto actual o no-ops si está apagada."""

    def __init__(
        self,
        *,
        tracer: Any | None = None,
        otel: _Otel | None = None,
        provider: Any | None = None,
        provider_propio: bool = False,
    ) -> None:
        self._tracer = tracer
        self._otel = otel
        self._provider = provider
        self._provider_propio = provider_propio

    @property
    def activo(self) -> bool:
        return self._tracer is not None and self._otel is not None

    @property
    def proveedor(self) -> Any | None:
        """Proveedor de trazas subyacente (para pruebas o scripts de traza)."""
        return self._provider

    def iniciar_span(
        self,
        nombre: str,
        *,
        atributos: Mapping[str, Any] | None = None,
        tipo: TipoSpan = "interno",
    ) -> SpanVox:
        """Crea un span hijo del contexto actual sin activarlo (p. ej. streaming)."""
        if self._tracer is None or self._otel is None:
            return SpanVox(None)
        kind = self._otel.span_kind.CLIENT if tipo == "cliente" else self._otel.span_kind.INTERNAL
        span = self._tracer.start_span(
            nombre,
            kind=kind,
            attributes=_solo_definidos(atributos),
        )
        return SpanVox(span, otel=self._otel)

    @contextmanager
    def abrir_span(
        self,
        nombre: str,
        *,
        atributos: Mapping[str, Any] | None = None,
        tipo: TipoSpan = "interno",
    ) -> Iterator[SpanVox]:
        """Abre un span hijo del contexto actual, lo hace actual y lo cierra siempre."""
        span_vox = self.iniciar_span(nombre, atributos=atributos, tipo=tipo)
        if not span_vox.activo or self._otel is None or span_vox._span is None:
            try:
                yield span_vox
            finally:
                span_vox.terminar()
            return
        with self._otel.trace.use_span(
            span_vox._span,
            end_on_exit=False,
            record_exception=False,
            set_status_on_exception=False,
        ):
            try:
                yield span_vox
            finally:
                span_vox.terminar()

    def apagar(self) -> None:
        """Fuerza flush de spans pendientes y apaga el proveedor solo si es propio."""
        provider = self._provider
        if provider is None:
            return
        with contextlib.suppress(Exception):
            provider.force_flush()
        if self._provider_propio:
            with contextlib.suppress(Exception):
                provider.shutdown()


TRAZAS_NOOP = Trazas()


def resolver_endpoint_otlp(settings: Settings) -> str | None:
    """Resuelve el endpoint de trazas OTLP HTTP/protobuf según la configuración estándar."""
    if settings.otel_exporter_otlp_traces_endpoint:
        return settings.otel_exporter_otlp_traces_endpoint
    base = settings.otel_exporter_otlp_endpoint
    if base:
        return f"{base.rstrip('/')}/v1/traces"
    return None


def nombre_proveedor_genai(modelo_chat: str, base_url: str = "") -> str:
    """Valor estable de `gen_ai.provider.name` para el endpoint compatible OpenAI de Vox.

    Vox habla la API compatible con OpenAI: si el modelo o la URL apuntan a DeepSeek se
    reporta `deepseek`; en el resto de los casos (OpenAI u otro compatible) `openai`.
    """
    modelo = modelo_chat.strip().lower()
    base = base_url.strip().lower()
    if modelo.startswith("deepseek") or "deepseek" in base:
        return "deepseek"
    return "openai"


def _crear_proveedor_otlp(settings: Settings, endpoint: str) -> TracerProvider | None:
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider as SdkTracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError:
        log_event("otel_unavailable", level="warning", reason="extra_otel_no_instalado")
        return None
    try:
        resource = Resource.create(
            {
                "service.name": settings.otel_service_name,
                "service.version": settings.app_version,
            }
        )
        proveedor = SdkTracerProvider(resource=resource)
        proveedor.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    except Exception as exc:
        log_event(
            "otel_unavailable",
            level="warning",
            reason="inicializacion_fallida",
            error_type=type(exc).__name__,
        )
        return None
    return proveedor


def crear_trazas(settings: Settings, *, tracer_provider: TracerProvider | None = None) -> Trazas:
    """Crea el trazador de la app; sin endpoint ni proveedor inyectado es no-op.

    Un `tracer_provider` inyectado (p. ej. con `InMemorySpanExporter` en pruebas) tiene
    prioridad sobre el endpoint y nunca se registra como proveedor global de OTel.
    """
    if settings.otel_sdk_disabled:
        return TRAZAS_NOOP
    if tracer_provider is not None:
        otel = _cargar_otel()
        if otel is None:
            return TRAZAS_NOOP
        tracer = tracer_provider.get_tracer("vox", settings.app_version)
        return Trazas(
            tracer=tracer,
            otel=otel,
            provider=tracer_provider,
            provider_propio=False,
        )
    endpoint = resolver_endpoint_otlp(settings)
    if endpoint is None:
        return TRAZAS_NOOP
    if settings.otel_exporter_otlp_protocol != "http/protobuf":
        return TRAZAS_NOOP
    proveedor = _crear_proveedor_otlp(settings, endpoint)
    if proveedor is None:
        return TRAZAS_NOOP
    otel = _cargar_otel()
    if otel is None:
        with contextlib.suppress(Exception):
            proveedor.shutdown()
        return TRAZAS_NOOP
    tracer = proveedor.get_tracer("vox", settings.app_version)
    return Trazas(tracer=tracer, otel=otel, provider=proveedor, provider_propio=True)


__all__ = [
    "ATRIBUTOS_ERROR_PERMITIDOS",
    "ATRIBUTOS_GENAI_PERMITIDOS",
    "ATRIBUTOS_PERMITIDOS",
    "ATRIBUTOS_VOX_PERMITIDOS",
    "OPERACION_BUSCAR_MEMORIA",
    "OPERACION_CHAT",
    "OPERACION_EMBEDDINGS",
    "OPERACION_HERRAMIENTA",
    "OPERACION_TURNO",
    "SPAN_MEMORIA_EXTRAER",
    "SPAN_MEMORIA_RECUPERAR",
    "SPAN_STT",
    "SPAN_TTS",
    "SPAN_TURNO",
    "TRAZAS_NOOP",
    "SpanVox",
    "TipoSpan",
    "Trazas",
    "crear_trazas",
    "nombre_proveedor_genai",
    "resolver_endpoint_otlp",
]
