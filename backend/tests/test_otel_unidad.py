"""Unidad del trazador OTel: configuración, no-op y proveedor inyectado en memoria."""

from __future__ import annotations

import builtins
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.observability.trazas import (
    crear_trazas,
    nombre_proveedor_genai,
    resolver_endpoint_otlp,
)
from tests.helpers import DATABASE_URL


def _bloquear_importacion_otel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simula la ausencia del extra [otel]: SDK y exportador no instalados.

    La API de OpenTelemetry puede estar presente como dependencia transitiva de
    FastAPI; el extra aporta el SDK y el exportador OTLP.
    """
    original = builtins.__import__

    def importar(
        name: str,
        globals: Any = None,
        locals: Any = None,
        fromlist: Any = (),
        level: int = 0,
    ) -> Any:
        if name.startswith(("opentelemetry.sdk", "opentelemetry.exporter")):
            raise ImportError("extra [otel] ausente (simulado)")
        return original(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", importar)


def _settings_otel(**overrides: Any) -> Settings:
    opciones: dict[str, Any] = {
        "database_url": DATABASE_URL,
        "openai_api_key": None,
        "otel_exporter_otlp_endpoint": None,
        "otel_exporter_otlp_traces_endpoint": None,
        "otel_sdk_disabled": False,
    }
    opciones.update(overrides)
    return Settings(**opciones)


@pytest.fixture
def proveedor_en_memoria() -> tuple[Any, Any]:
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "vox-test"}))
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider, exporter


def test_settings_otel_valores_por_defecto_y_validacion() -> None:
    settings = Settings(database_url=DATABASE_URL)
    assert settings.otel_service_name == "vox-backend"
    assert settings.otel_exporter_otlp_endpoint is None
    assert settings.otel_exporter_otlp_traces_endpoint is None
    assert settings.otel_exporter_otlp_protocol == "http/protobuf"
    assert settings.otel_sdk_disabled is False
    assert settings.otel_instrumentation_genai_capture_content == "NO_CONTENT"

    vacio = _settings_otel(
        otel_exporter_otlp_endpoint="   ",
        otel_exporter_otlp_traces_endpoint="",
        otel_service_name="  vox-custom  ",
    )
    assert vacio.otel_exporter_otlp_endpoint is None
    assert vacio.otel_exporter_otlp_traces_endpoint is None
    assert vacio.otel_service_name == "vox-custom"

    with pytest.raises(ValidationError):
        _settings_otel(otel_exporter_otlp_endpoint="ftp://colector:4318")
    with pytest.raises(ValidationError):
        _settings_otel(otel_exporter_otlp_traces_endpoint="colector:4318/v1/traces")
    with pytest.raises(ValidationError):
        _settings_otel(otel_exporter_otlp_protocol="grpc")
    with pytest.raises(ValidationError):
        _settings_otel(otel_instrumentation_genai_capture_content="SPAN_ONLY")
    with pytest.raises(ValidationError):
        _settings_otel(otel_service_name="   ")


def test_resolver_endpoint_otlp_agrega_la_ruta_de_traces_y_respeta_la_especifica() -> None:
    assert resolver_endpoint_otlp(_settings_otel()) is None
    assert (
        resolver_endpoint_otlp(_settings_otel(otel_exporter_otlp_endpoint="http://colector:4318"))
        == "http://colector:4318/v1/traces"
    )
    assert (
        resolver_endpoint_otlp(_settings_otel(otel_exporter_otlp_endpoint="http://colector:4318/"))
        == "http://colector:4318/v1/traces"
    )
    assert (
        resolver_endpoint_otlp(
            _settings_otel(
                otel_exporter_otlp_endpoint="http://colector:4318",
                otel_exporter_otlp_traces_endpoint="https://otro.example/custom/traces",
            )
        )
        == "https://otro.example/custom/traces"
    )


@pytest.mark.parametrize(
    ("modelo", "base_url", "esperado"),
    [
        ("gpt-4o-mini", "https://api.openai.com/v1", "openai"),
        ("gpt-4o-mini", "http://127.0.0.1:8787/v1", "openai"),
        ("deepseek-v4.1-flash", "https://opencode.ai/inference/openai/v1", "deepseek"),
        ("otro-modelo", "https://api.deepseek.com/v1", "deepseek"),
    ],
)
def test_nombre_proveedor_genai_es_estable_y_documentado(
    modelo: str, base_url: str, esperado: str
) -> None:
    assert nombre_proveedor_genai(modelo, base_url) == esperado


def test_sin_endpoint_es_noop_y_no_importa_el_sdk(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.observability import trazas as modulo_trazas

    _bloquear_importacion_otel(monkeypatch)

    def no_debe_cargarse() -> Any:
        raise AssertionError("sin endpoint no se debe importar OpenTelemetry")

    monkeypatch.setattr(modulo_trazas, "_cargar_otel", no_debe_cargarse)
    trazas = crear_trazas(_settings_otel())

    assert trazas.activo is False
    assert trazas.proveedor is None
    with trazas.abrir_span("vox.noop", atributos={"vox.a": 1}) as span:
        assert span.activo is False
        span.poner("vox.b", 2)
        span.poner_si("vox.c", None)
        span.poner_duracion("vox.duracion_ms")
        span.marcar_error("fallo")
    directo = trazas.iniciar_span("vox.noop.directo")
    assert directo.activo is False
    directo.terminar()
    trazas.apagar()


def test_endpoint_con_extra_ausente_no_falla_y_el_backend_arranca(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _bloquear_importacion_otel(monkeypatch)
    settings = _settings_otel(otel_exporter_otlp_endpoint="http://127.0.0.1:4318")
    app = create_app(settings)

    assert app.state.trazas.activo is False
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert app.state.trazas.activo is False
    assert app.state.trazas.activo is False


def test_otel_deshabilitado_es_noop_aunque_haya_endpoint_o_proveedor(
    proveedor_en_memoria: tuple[Any, Any],
) -> None:
    provider, exporter = proveedor_en_memoria
    settings = _settings_otel(
        otel_sdk_disabled=True,
        otel_exporter_otlp_endpoint="http://127.0.0.1:4318",
    )
    trazas = crear_trazas(settings, tracer_provider=provider)

    assert trazas.activo is False
    with trazas.abrir_span("vox.noop") as span:
        assert span.activo is False
    trazas.apagar()
    assert exporter.get_finished_spans() == ()


def test_trazador_inyectado_crea_arbol_sin_tocar_el_proveedor_global(
    proveedor_en_memoria: tuple[Any, Any],
) -> None:
    from opentelemetry import trace as otel_trace
    from opentelemetry.trace import SpanKind, StatusCode

    provider, exporter = proveedor_en_memoria
    global_antes = otel_trace.get_tracer_provider()

    trazas = crear_trazas(_settings_otel(), tracer_provider=provider)
    assert trazas.activo is True
    assert trazas.proveedor is provider

    with trazas.abrir_span(
        "vox.padre", atributos={"vox.a": 1, "vox.omitido": None}, tipo="interno"
    ) as padre:
        assert padre.activo is True
        padre.poner("vox.b", 2)
        padre.poner_si("vox.no_va", None)
        with trazas.abrir_span("vox.hijo", atributos={"vox.hijo": True}, tipo="cliente") as hijo:
            hijo.marcar_error("fallo_x")
            hijo.poner_duracion("vox.duracion_ms")

    assert otel_trace.get_tracer_provider() is global_antes

    spans = {span.name: span for span in exporter.get_finished_spans()}
    assert set(spans) == {"vox.padre", "vox.hijo"}
    padre_span = spans["vox.padre"]
    hijo_span = spans["vox.hijo"]
    assert padre_span.kind is SpanKind.INTERNAL
    assert hijo_span.kind is SpanKind.CLIENT
    assert padre_span.parent is None
    assert hijo_span.parent is not None
    assert hijo_span.parent.span_id == padre_span.context.span_id
    assert hijo_span.context.trace_id == padre_span.context.trace_id

    attrs_padre = dict(padre_span.attributes or {})
    assert attrs_padre == {"vox.a": 1, "vox.b": 2}
    attrs_hijo = dict(hijo_span.attributes or {})
    assert attrs_hijo["vox.hijo"] is True
    assert attrs_hijo["error.type"] == "fallo_x"
    assert isinstance(attrs_hijo["vox.duracion_ms"], float)
    assert attrs_hijo["vox.duracion_ms"] >= 0
    assert hijo_span.status.status_code is StatusCode.ERROR
    assert padre_span.status.status_code is not StatusCode.ERROR
    assert list(padre_span.events) == []
    assert list(hijo_span.events) == []

    # apagar hace flush pero no apaga un proveedor ajeno: se puede seguir trazando.
    trazas.apagar()
    with trazas.abrir_span("vox.despues"):
        pass
    assert "vox.despues" in {span.name for span in exporter.get_finished_spans()}


def test_proveedor_otlp_propio_usa_resource_service_name_y_version() -> None:
    settings = _settings_otel(
        otel_exporter_otlp_endpoint="http://127.0.0.1:4318",
        otel_service_name="vox-backend",
        app_version="0.1.0",
    )
    trazas = crear_trazas(settings)

    assert trazas.activo is True
    provider = trazas.proveedor
    assert provider is not None
    attrs = provider.resource.attributes
    assert attrs["service.name"] == "vox-backend"
    assert attrs["service.version"] == "0.1.0"
    trazas.apagar()

    personalizado = crear_trazas(
        _settings_otel(
            otel_exporter_otlp_endpoint="http://127.0.0.1:4318",
            otel_service_name="vox-otro",
        )
    )
    assert personalizado.proveedor is not None
    assert personalizado.proveedor.resource.attributes["service.name"] == "vox-otro"
    personalizado.apagar()
