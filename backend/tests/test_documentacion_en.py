"""Pruebas de equivalencia ES/EN de los README y trazabilidad del portafolio."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from evals.resultados import RESULTADOS_DIR
from evals.tabla_resultados import TRAZA_EJEMPLO

RAIZ = Path(__file__).resolve().parents[2]
README_ES = RAIZ / "README.md"
README_EN = RAIZ / "README.en.md"
PORTAFOLIO = RAIZ / "docs" / "portafolio.md"

ARTEFACTOS_ENLAZADOS = (
    "GLOSSARY.md",
    ".scratch/asistente-voz/spec.md",
    "LICENSE",
    "docs/deploy.md",
    "docs/portafolio.md",
    "docs/demo/guion.md",
    "docs/demo/vox-demo.mp4",
    "docs/demo/vox-demo-poster.png",
    "docs/demo/vox-demo.es.vtt",
    "docs/evaluacion-voz.md",
    "docs/observabilidad/traza-ejemplo.json",
    "docs/observabilidad/traza-ejemplo.png",
    "docs/configuracion.md",
    "docs/funcionalidades.md",
    "backend/evals/README.md",
)
ETIQUETAS_METRICAS = (
    "Tool calling",
    "Memoria",
    "Interrupción / VAD",
    "Primer audio p50 / p95",
    "Costo por Turno",
    "Tasa de error",
    "Traza OTel",
)


def _h2(texto: str) -> list[str]:
    return re.findall(r"(?m)^## (.+)$", texto)


def _h3(texto: str) -> list[str]:
    return re.findall(r"(?m)^### (.+)$", texto)


def _ultimo_resultado(patron: str) -> dict[str, Any]:
    rutas = sorted(RESULTADOS_DIR.glob(patron))
    assert rutas, f"No hay resultados {patron} en {RESULTADOS_DIR}"
    datos: Any = json.loads(rutas[-1].read_text(encoding="utf-8"))
    assert isinstance(datos, dict)
    return datos


def test_readme_en_existe_y_esta_enlazado_en_ambos_sentidos_en_la_primera_pantalla() -> None:
    assert README_EN.exists()
    texto_es = README_ES.read_text(encoding="utf-8")
    texto_en = README_EN.read_text(encoding="utf-8")
    assert "[English](README.en.md)" in texto_es[:1200]
    assert "[Español](README.md)" in texto_en[:1200]
    assert "Español ·" in texto_es[:600]
    assert "English" in texto_en[:600]
    # Los marcadores de la tabla generada y los tres límites están arriba del todo.
    indice_que_es = texto_es.index("## Qué es Vox")
    indice_que_en = texto_en.index("## What Vox is")
    assert texto_es.index("<!-- resultados:inicio -->") < indice_que_es
    assert texto_en.index("<!-- resultados:inicio -->") < indice_que_en
    assert texto_es.index("### Tres límites honestos") < indice_que_es
    assert texto_en.index("### Three honest limits") < indice_que_en
    assert texto_es.index("docs/demo/vox-demo.mp4") < indice_que_es
    assert texto_en.index("docs/demo/vox-demo.mp4") < indice_que_en


def test_readmes_es_y_en_tienen_las_mismas_secciones_y_encabezados_equivalentes() -> None:
    texto_es = README_ES.read_text(encoding="utf-8")
    texto_en = README_EN.read_text(encoding="utf-8")
    h2_es = _h2(texto_es)
    h2_en = _h2(texto_en)
    assert len(h2_es) == len(h2_en)
    assert len(_h3(texto_es)) == len(_h3(texto_en))
    esperadas_es = [
        "Resultados de la evaluación",
        "Qué es Vox",
        "Demo",
        "Cómo se evalúa (y qué NO prueba)",
        "Arquitectura y decisiones",
        "Quick start (Docker Compose)",
        "Tests y CI",
        "Observabilidad",
        "Despliegue (pendiente de activación)",
        "Limitaciones y próximos pasos",
        "Documentación",
        "Licencia",
    ]
    assert h2_es == esperadas_es
    assert h2_en == [
        "Evaluation results",
        "What Vox is",
        "Demo",
        "How it is evaluated (and what it does NOT test)",
        "Architecture and decisions",
        "Quick start (Docker Compose)",
        "Tests and CI",
        "Observability",
        "Deployment (pending activation)",
        "Limitations and next steps",
        "Documentation",
        "License",
    ]


def test_ambos_readme_enlazan_los_mismos_artefactos_y_todos_los_adrs() -> None:
    adrs = sorted((RAIZ / "docs" / "adr").glob("*.md"))
    assert len(adrs) == 9
    for numero in ("0001", "0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009"):
        assert any(adr.name.startswith(numero) for adr in adrs), f"Falta el ADR {numero}"
    for readme in (README_ES, README_EN):
        texto = readme.read_text(encoding="utf-8")
        for objetivo in ARTEFACTOS_ENLAZADOS:
            assert objetivo in texto, f"{readme.name} no enlaza {objetivo}"
        for adr in adrs:
            assert adr.name in texto, f"{readme.name} no enlaza el ADR {adr.name}"
        assert "0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md" in texto
        assert "0009-otel-genai-opt-in.md" in texto


def test_readme_es_tiene_las_metricas_de_la_tabla_y_el_readme_en_su_version_inglesa() -> None:
    tabla_es = README_ES.read_text(encoding="utf-8")
    tabla_en = README_EN.read_text(encoding="utf-8")
    for etiqueta in ETIQUETAS_METRICAS:
        assert etiqueta in tabla_es, f"Falta la métrica {etiqueta} en README.md"
    for etiqueta in (
        "Tool calling",
        "Memory",
        "Interruption / VAD",
        "Time to first audio p50 / p95",
        "Cost per Turn",
        "Error rate",
        "OTel trace",
    ):
        assert etiqueta in tabla_en, f"Falta la métrica {etiqueta} en README.en.md"
    assert "pendiente de clave OpenCode Go" not in tabla_es
    assert "pending OpenCode Go key" not in tabla_en
    assert "opencode-go (deepseek-v4.1-flash)" in tabla_es
    assert "opencode-go (deepseek-v4.1-flash)" in tabla_en
    assert "no disponible" in tabla_es
    assert "not available" in tabla_en


def test_portafolio_enlaza_readmes_resultados_y_video() -> None:
    portafolio = PORTAFOLIO.read_text(encoding="utf-8")
    for destino in (
        "../README.md",
        "../README.en.md",
        "evaluacion-voz.md",
        "demo/vox-demo.mp4",
        "demo/guion.md",
        "deploy.md",
        "observabilidad.md",
        "adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md",
    ):
        assert destino in portafolio, f"docs/portafolio.md no enlaza {destino}"


def test_portafolio_cifras_trazables_a_los_json_crudos() -> None:
    portafolio = PORTAFOLIO.read_text(encoding="utf-8")

    tool_calling = _ultimo_resultado("*-tool_calling-fake.json")
    resumen_tc = tool_calling["resumen"]
    assert f"{resumen_tc['aciertos']}/{resumen_tc['n']}" in portafolio
    assert f"{resumen_tc['exactitud'] * 100:.1f} %" in portafolio
    ic_tc = resumen_tc["ic95_wilson"]
    assert f"[{ic_tc[0] * 100:.1f}, {ic_tc[1] * 100:.1f}]" in portafolio

    memoria = _ultimo_resultado("*-memoria-fake.json")
    resumen_mem = memoria["resumen"]
    assert f"{resumen_mem['aciertos']}/{resumen_mem['n']}" in portafolio
    assert f"{resumen_mem['exactitud'] * 100:.1f} %" in portafolio
    inyeccion = resumen_mem["latencia_inyeccion_ms"]
    assert f"{inyeccion['p50']:.1f} ms" in portafolio
    assert f"{inyeccion['p95']:.1f} ms" in portafolio
    assert f"{memoria['contaminacion_perfiles']} contaminación" in portafolio
    assert f"{memoria['duplicados_residuales']} duplicados" in portafolio

    interrupcion = _ultimo_resultado("*-interrupcion-fake.json")
    resumen_int = interrupcion["resumen"]
    assert f"{resumen_int['passed']}/{resumen_int['n']}" in portafolio
    tiempos = resumen_int["tiempos_ms"]
    assert f"{tiempos['deteccion_inicio_ms']['p50']:.1f} ms" in portafolio
    assert f"{tiempos['envio_fin_voz_ms']['p50']:.1f} ms" in portafolio

    latencia = _ultimo_resultado("*-latencia-fake.json")
    resumen_lat = latencia["resumen"]
    assert f"{resumen_lat['primer_audio_ms']['p50']:.1f} ms" in portafolio
    assert f"{resumen_lat['primer_audio_ms']['p95']:.1f} ms" in portafolio
    assert f"{resumen_lat['etapas_ms']['total_ms']['p50']:.1f} ms" in portafolio
    assert f"{resumen_lat['tasa_error'] * 100:.1f} %" in portafolio
    assert resumen_lat["costo_usd"] is None
    assert "no disponible" in portafolio

    latencia_real = _ultimo_resultado("*-latencia-opencode-go.json")
    resumen_real = latencia_real["resumen"]
    assert f"{resumen_real['aciertos']}/{resumen_real['n']}" in portafolio
    assert f"{resumen_real['primer_audio_ms']['p50']:.1f} ms" in portafolio
    assert f"{resumen_real['primer_audio_ms']['p95']:.1f} ms" in portafolio
    assert f"{resumen_real['etapas_ms']['total_ms']['p50']:.1f} ms" in portafolio
    assert f"{resumen_real['etapas_ms']['total_ms']['p95']:.1f} ms" in portafolio
    assert f"{resumen_real['tasa_error'] * 100:.1f} %" in portafolio
    ic_real = resumen_real["tasa_error_ic95_wilson"]
    assert f"[{ic_real[0] * 100:.1f}, {ic_real[1] * 100:.1f}]" in portafolio
    assert f"USD {resumen_real['costo_usd']:.4f}" in portafolio
    assert f"{resumen_real['costo_medio_usd']:.6f} USD" in portafolio
    assert f"USD {latencia_real['uso_proveedor']['totales']['costo_usd']:.4f}" in portafolio

    traza = json.loads(TRAZA_EJEMPLO.read_text(encoding="utf-8"))
    spans = sum(
        len(scope.get("spans", []))
        for resource in traza.get("resourceSpans", [])
        for scope in resource.get("scopeSpans", [])
    )
    assert spans > 0
    assert f"{spans} spans" in portafolio


def test_readmes_citan_latencia_real_y_costo_total_trazables_a_los_json() -> None:
    tool_calling = _ultimo_resultado("*-tool_calling-opencode-go.json")
    memoria = _ultimo_resultado("*-memoria-opencode-go.json")
    latencia = _ultimo_resultado("*-latencia-opencode-go.json")
    total = (
        tool_calling["uso_proveedor"]["totales"]["costo_usd"]
        + memoria["uso_proveedor"]["totales"]["costo_usd"]
        + latencia["uso_proveedor"]["totales"]["costo_usd"]
    )
    resumen = latencia["resumen"]
    for readme in (README_ES, README_EN):
        texto = readme.read_text(encoding="utf-8")
        assert f"USD {total:.4f}" in texto, readme.name
        assert f"USD {resumen['costo_usd']:.4f}" in texto, readme.name
        assert f"USD {latencia['uso_proveedor']['totales']['costo_usd']:.4f}" in texto, readme.name
        assert f"{resumen['primer_audio_ms']['p50']:.1f} ms" in texto, readme.name
        assert f"{resumen['primer_audio_ms']['p95']:.1f} ms" in texto, readme.name


def test_readmes_no_prometen_produccion_ni_demo_activa() -> None:
    for readme in (README_ES, README_EN):
        texto = readme.read_text(encoding="utf-8").lower()
        for promesa in (
            "production-ready",
            "listo para producción",
            "la demo pública está activa",
            "the public demo is live",
            "live demo:",
        ):
            assert promesa not in texto, f"{readme.name} promete {promesa!r}"
    assert "proyecto de portafolio" in README_ES.read_text(encoding="utf-8").lower()
    assert "portfolio project" in README_EN.read_text(encoding="utf-8").lower()
