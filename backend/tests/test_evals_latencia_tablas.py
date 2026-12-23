"""Tablas Markdown para resultados crudos del banco ``latencia``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from evals.cli import main
from evals.tablas import (
    tabla_escenarios_latencia,
    tabla_resumen_latencia,
    tablas_markdown,
)


def _stats(
    *,
    n: int = 2,
    estados: dict[str, int] | None = None,
    p50: float = 100.0,
    p95: float = 200.0,
    tasa_error: float = 0.0,
    ic: list[float] | None = None,
    costo: float | None = None,
) -> dict[str, Any]:
    return {
        "n": n,
        "intentos": n,
        "aciertos": n,
        "estados": estados or {"completado": n, "interrumpido": 0, "fallido": 0, "error": 0},
        "fallidos": (estados or {}).get("fallido", 0),
        "interrupciones": (estados or {}).get("interrumpido", 0),
        "errores": 0,
        "tasa_error": tasa_error,
        "tasa_error_ic95_wilson": ic or [0.0, 0.0],
        "primer_audio_ms": {"n": n, "p50": p50, "p95": p95, "media": p50},
        "etapas_ms": {
            "stt_ms": {"n": n, "p50": 10.0, "p95": 20.0, "media": 15.0},
            "contexto_ms": {"n": n, "p50": 30.0, "p95": 40.0, "media": 35.0},
            "primer_delta_ms": {"n": n, "p50": 50.0, "p95": 60.0, "media": 55.0},
            "tts_ms": {"n": n, "p50": 70.0, "p95": 80.0, "media": 75.0},
            "total_ms": {"n": n, "p50": 230.0, "p95": 260.0, "media": 245.0},
        },
        "tokens": {"entrada": 22, "salida": 14, "total": 36, "disponible": True},
        "costo_usd": costo,
        "costo_medio_usd": None if costo is None else round(costo / n, 8),
    }


def _resultado() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "modo": "fake",
        "banco": {"id": "latencia", "version": 1, "sha256": "f" * 64, "n": 6},
        "resumen": _stats(
            n=6,
            estados={"completado": 4, "interrumpido": 1, "fallido": 1, "error": 0},
            p50=1010.0,
            p95=2020.0,
            tasa_error=0.1667,
            ic=[0.0301, 0.5635],
        ),
        "por_escenario": {
            "sin_herramienta": _stats(n=2),
            "interrumpido": _stats(
                n=2,
                estados={"completado": 0, "interrumpido": 2, "fallido": 0, "error": 0},
            ),
            "fallido": _stats(
                n=2,
                estados={"completado": 0, "interrumpido": 0, "fallido": 2, "error": 0},
                tasa_error=1.0,
                ic=[0.3424, 1.0],
            ),
        },
    }


def test_tabla_resumen_latencia_exacta() -> None:
    tabla = tabla_resumen_latencia(_resultado())
    assert tabla == "\n".join(
        [
            "| Modo | Condición | Banco | N | Estados | Interrupciones "
            "| Tasa de error (IC 95 %) | Primer audio p50/p95 (ms) | Total p50/p95 (ms) "
            "| Tokens (ent/sal) | Costo (USD) |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
            "| fake (determinista) | overhead propio sin red ni modelo | latencia v1 | 6 "
            "| completado 4, interrumpido 1, fallido 1 | 1 "
            "| 16.7 % [3.0, 56.4] | 1010.0 / 2020.0 | 230.0 / 260.0 | 22/14 | no disponible |",
        ]
    )


def test_tabla_escenarios_latencia_exacta() -> None:
    tabla = tabla_escenarios_latencia(_resultado())
    lineas = tabla.splitlines()
    assert lineas[0] == (
        "| Escenario | N | Estados | Primer audio p50/p95 (ms) | STT p50/p95 (ms) "
        "| Contexto p50/p95 (ms) | Primer delta p50/p95 (ms) | TTS p50/p95 (ms) "
        "| Total p50/p95 (ms) | Tasa de error (IC 95 %) | Costo (USD) |"
    )
    assert lineas[2] == (
        "| fallido | 2 | fallido 2 | 100.0 / 200.0 | 10.0 / 20.0 | 30.0 / 40.0 "
        "| 50.0 / 60.0 | 70.0 / 80.0 | 230.0 / 260.0 | 100.0 % [34.2, 100.0] "
        "| no disponible |"
    )
    assert (
        "| interrumpido | 2 | interrumpido 2 | 100.0 / 200.0 | 10.0 / 20.0 | "
        "30.0 / 40.0 | 50.0 / 60.0 | 70.0 / 80.0 | 230.0 / 260.0 | 0.0 % [0.0, 0.0] "
        "| no disponible |"
    ) in tabla
    assert (
        "| sin_herramienta | 2 | completado 2 | 100.0 / 200.0 | 10.0 / 20.0 | 30.0 / 40.0 "
        "| 50.0 / 60.0 | 70.0 / 80.0 | 230.0 / 260.0 | 0.0 % [0.0, 0.0] | no disponible |"
    ) in tabla


def test_tabla_latencia_muestra_costo_si_existe() -> None:
    resultado = _resultado()
    resultado["modo"] = "opencode-go"
    stats = _stats(n=5, costo=0.0125)
    resultado["resumen"] = stats
    resultado["por_escenario"] = {"sin_herramienta": stats}
    resumen = tabla_resumen_latencia(resultado).splitlines()[2]
    assert "opencode-go" in resumen
    assert "LLM/embeddings reales; audio simulado" in resumen
    assert "| 0.0125 |" in resumen
    escenarios = tabla_escenarios_latencia(resultado).splitlines()[2]
    assert "| 0.0125 |" in escenarios


def test_tabla_latencia_muestra_costo_positivo_muy_chico_sin_redondear_a_cero() -> None:
    resultado = _resultado()
    stats = _stats(n=5, costo=0.0000005)
    resultado["modo"] = "opencode-go"
    resultado["resumen"] = stats
    resultado["por_escenario"] = {"fallido": stats}
    resumen = tabla_resumen_latencia(resultado).splitlines()[2]
    assert "| 0.00000050 |" in resumen
    assert "| 0.00000000 |" not in resumen
    escenarios = tabla_escenarios_latencia(resultado).splitlines()[2]
    assert "| 0.00000050 |" in escenarios


def test_tablas_markdown_despacha_latencia() -> None:
    resultado = _resultado()
    assert tablas_markdown(resultado) == (
        tabla_resumen_latencia(resultado) + "\n\n" + tabla_escenarios_latencia(resultado)
    )


def test_tabla_latencia_tolera_datos_ausentes() -> None:
    resultado = {"modo": "fake", "banco": {"id": "latencia", "version": 1}}
    resumen = tabla_resumen_latencia(resultado).splitlines()[2]
    assert "latencia v1" in resumen
    assert "| 0 | — | 0 | — | — / — | — / — | no disponible | no disponible |" in resumen
    assert "— / —" in resumen
    assert "no disponible" in resumen
    escenarios = tabla_escenarios_latencia(resultado).splitlines()
    assert len(escenarios) == 2
    assert "— / —" in tablas_markdown(resultado)


def test_cli_tablas_imprime_tablas_de_latencia(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "latencia.json"
    ruta.write_text(json.dumps(_resultado(), ensure_ascii=False), encoding="utf-8")
    assert main(["tablas", str(ruta)]) == 0
    salida = capsys.readouterr().out
    assert "| Modo | Condición | Banco | N | Estados |" in salida
    assert "| fake (determinista) | overhead propio sin red ni modelo | latencia v1 | 6 |" in salida
    assert "| Escenario | N | Estados | Primer audio p50/p95 (ms) |" in salida
    assert "| sin_herramienta | 2 | completado 2 |" in salida
