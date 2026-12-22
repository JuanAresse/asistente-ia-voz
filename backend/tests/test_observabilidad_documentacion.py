"""Contratos estáticos de documentación, variables y perfil local de observabilidad."""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
VARIABLES_OTEL = (
    "OTEL_SERVICE_NAME",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT",
    "OTEL_EXPORTER_OTLP_PROTOCOL",
    "OTEL_SDK_DISABLED",
    "OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT",
)


def _linea_variable(texto: str, variable: str) -> str:
    patron = re.compile(rf"^\s*#?\s*{variable}\s*=", re.MULTILINE)
    coincidencia = patron.search(texto)
    assert coincidencia is not None, f"Falta {variable}"
    inicio = texto.rfind("\n", 0, coincidencia.start()) + 1
    fin = texto.find("\n", coincidencia.end())
    if fin == -1:
        fin = len(texto)
    return texto[inicio:fin].strip()


def test_variables_otel_estan_documentadas_y_apagadas_por_defecto() -> None:
    for nombre in (".env.example", ".env.production.example"):
        texto = (RAIZ / nombre).read_text(encoding="utf-8")
        for variable in VARIABLES_OTEL:
            linea = _linea_variable(texto, variable)
            assert linea.startswith("#"), f"{variable} debe estar comentada en {nombre}"
            assert variable in linea

    deploy = (RAIZ / "docs" / "deploy.md").read_text(encoding="utf-8")
    for variable in VARIABLES_OTEL:
        assert variable in deploy, f"Falta {variable} en docs/deploy.md"
    assert "docs/observabilidad.md" in deploy
    assert "0009-otel-genai-opt-in.md" in deploy

    prod = (RAIZ / "docker-compose.prod.yml").read_text(encoding="utf-8")
    for variable in VARIABLES_OTEL:
        assert f"{variable}: ${{{variable}:" in prod, f"Producción no admite {variable}"
    assert "OTEL_EXPORTER_OTLP_ENDPOINT: ${OTEL_EXPORTER_OTLP_ENDPOINT:-}" in prod
    assert "OTEL_SDK_DISABLED: ${OTEL_SDK_DISABLED:-false}" in prod
    assert "otel-collector" not in prod and "jaeger" not in prod.lower()


def test_perfil_compose_opcional_con_colector_y_jaeger() -> None:
    ruta = RAIZ / "deploy" / "observabilidad" / "docker-compose.otel.yml"
    assert ruta.exists()
    texto = ruta.read_text(encoding="utf-8")
    for esperado in (
        "otel-collector:",
        "jaeger:",
        "otel/opentelemetry-collector-contrib:",
        "jaegertracing/all-in-one:",
        "4318:4318",
        "16686:16686",
        "otel_collector_config",
        "otlp/jaeger",
    ):
        assert esperado in texto, f"Falta {esperado} en {ruta.name}"

    docs = (RAIZ / "docs" / "observabilidad.md").read_text(encoding="utf-8")
    assert "../deploy/observabilidad/docker-compose.otel.yml" in docs
    assert "docker compose -f deploy/observabilidad/docker-compose.otel.yml up -d" in docs
    assert "http://localhost:16686" in docs
    assert "OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318" in docs


def test_adr_0009_y_readme_documentan_estandar_arbol_privacidad_y_huecos() -> None:
    adr = (RAIZ / "docs" / "adr" / "0009-otel-genai-opt-in.md").read_text(encoding="utf-8")
    for esperado in (
        "v0.1.0",
        "2026-11-21",
        "schema URL",
        "v1.45.0",
        "invoke_agent Vox",
        "gen_ai.client.inference",
        "gen_ai.client.embeddings",
        "gen_ai.memory.client",
        "search_memory",
        "vox.memory.extract",
        "vox.stt.transcribe",
        "vox.tts.synthesize",
        "vox.turn.status",
        "NO_CONTENT",
        "force_flush",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "P5",
        "Interrupción",
    ):
        assert esperado.lower() in adr.lower(), f"Falta {esperado!r} en el ADR 0009"
    for hueco in ("STT", "TTS", "extracción", "Interrupción", "Schema URL"):
        assert hueco.lower() in adr.lower()
    assert "../observabilidad/traza-ejemplo.json" in adr
    assert "../observabilidad/traza-ejemplo.png" in adr
    assert "../observabilidad.md" in adr

    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    assert "## Observabilidad" in readme
    for enlace in (
        "docs/observabilidad.md",
        "docs/observabilidad/traza-ejemplo.json",
        "docs/observabilidad/traza-ejemplo.png",
        "docs/adr/0009-otel-genai-opt-in.md",
        "deploy/observabilidad/docker-compose.otel.yml",
    ):
        assert enlace in readme, f"README no enlaza {enlace}"
    assert "python -m evals.traza_ejemplo" in readme

    docs = (RAIZ / "docs" / "observabilidad.md").read_text(encoding="utf-8")
    for esperado in (
        "python -m evals.traza_ejemplo",
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "OTEL_SERVICE_NAME",
        "NO_CONTENT",
        "observabilidad/traza-ejemplo.json",
        "observabilidad/traza-ejemplo.png",
        "search_memory",
        "vox.memory.extract",
    ):
        assert esperado in docs, f"Falta {esperado!r} en docs/observabilidad.md"
