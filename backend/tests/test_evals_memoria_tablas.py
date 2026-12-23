"""Pruebas de las tablas Markdown para resultados crudos del banco ``memoria``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from evals.cli import main
from evals.estadistica import ic_wilson_redondeado
from evals.tablas import (
    tabla_categorias_memoria,
    tabla_resumen_memoria,
    tablas_markdown,
)


def _stats(n: int = 30, aciertos: int = 30) -> dict[str, Any]:
    return {
        "n": n,
        "aciertos": aciertos,
        "exactitud": round(aciertos / n, 4) if n else 0.0,
        "ic95_wilson": ic_wilson_redondeado(aciertos, n),
        "latencia_inyeccion_ms": {"p50": 652.19, "p95": 805.37},
        "tasa_error": 0.0,
        "errores": 0,
    }


def _resultado_memoria() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "modo": "fake",
        "banco": {"id": "memoria", "version": 1, "sha256": "abc", "n": 30},
        "resumen": _stats(),
        "por_categoria": {
            "guardar_explicito": _stats(n=4, aciertos=4),
            "aislar_perfiles": _stats(n=4, aciertos=3),
        },
        "contaminacion_perfiles": 0,
        "duplicados_residuales": 0,
        "latencia_inyeccion_ms": {"p50": 652.19, "p95": 805.37},
    }


def test_tabla_resumen_memoria_exacta() -> None:
    tabla = tabla_resumen_memoria(_resultado_memoria())
    assert tabla == "\n".join(
        [
            "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) "
            "| Inyección p95 (ms) | Contaminación | Duplicados residuales "
            "| Tokens (ent/sal) | Costo (USD) | Tasa de error |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
            "| fake (determinista) | memoria v1 | 30 | 30/30 | 100.0 % [88.7, 100.0] "
            "| 652.2 | 805.4 | 0 | 0 | no disponible | no disponible | 0.0 % |",
        ]
    )


def test_tabla_categorias_memoria_exacta() -> None:
    tabla = tabla_categorias_memoria(_resultado_memoria())
    assert tabla == "\n".join(
        [
            "| Categoría | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) "
            "| Inyección p95 (ms) | Tokens (ent/sal) | Costo (USD) | Tasa de error |",
            "|---|---|---|---|---|---|---|---|---|",
            "| aislar_perfiles | 4 | 3/4 | 75.0 % [30.1, 95.4] | 652.2 | 805.4 "
            "| no disponible | no disponible | 0.0 % |",
            "| guardar_explicito | 4 | 4/4 | 100.0 % [51.0, 100.0] | 652.2 | 805.4 "
            "| no disponible | no disponible | 0.0 % |",
        ]
    )


def test_tablas_markdown_despacha_memoria() -> None:
    resultado = _resultado_memoria()
    assert tablas_markdown(resultado) == (
        tabla_resumen_memoria(resultado) + "\n\n" + tabla_categorias_memoria(resultado)
    )
    # Un resultado de tool_calling sigue usando las tablas clásicas.
    tool = {
        "modo": "fake",
        "banco": {"id": "tool_calling", "version": 1},
        "resumen": {
            "n": 1,
            "aciertos": 1,
            "exactitud": 1.0,
            "ic95_wilson": [0.2065, 1.0],
            "latencia_ms": {"p50": 1.0, "p95": 1.0},
            "pasos_medios": 1.0,
            "tokens": {"entrada": 1, "salida": 1, "total": 2, "disponible": True},
            "costo_usd": None,
            "tasa_error": 0.0,
            "errores": 0,
        },
        "por_categoria": {},
    }
    assert "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) |" in tablas_markdown(
        tool
    )


def test_tabla_memoria_tolera_datos_ausentes() -> None:
    resultado = _resultado_memoria()
    resultado["resumen"] = {
        "n": 0,
        "aciertos": 0,
        "exactitud": 0.0,
        "ic95_wilson": [0.0, 1.0],
        "latencia_inyeccion_ms": {"p50": None, "p95": None},
        "tasa_error": 0.0,
        "errores": 0,
    }
    fila = tabla_resumen_memoria(resultado).splitlines()[2]
    assert (
        "| 0/0 | 0.0 % [0.0, 100.0] | — | — | 0 | 0 | no disponible | no disponible | 0.0 % |"
        in fila
    )


def test_cli_tablas_imprime_tablas_de_memoria(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ruta = tmp_path / "memoria.json"
    ruta.write_text(json.dumps(_resultado_memoria(), ensure_ascii=False), encoding="utf-8")
    assert main(["tablas", str(ruta)]) == 0
    salida = capsys.readouterr().out
    assert "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) |" in salida
    assert "| fake (determinista) | memoria v1 | 30 | 30/30 | 100.0 % [88.7, 100.0] |" in salida
    assert "| guardar_explicito | 4 | 4/4 | 100.0 % [51.0, 100.0] |" in salida


def test_tablas_memoria_muestran_aciertos_literal_si_existen() -> None:
    resultado = _resultado_memoria()
    resultado["modo"] = "opencode-go"
    resultado["resumen"].update({"aciertos_literal": 20, "exactitud_literal": 0.6667})
    resultado["por_categoria"]["guardar_explicito"].update({"aciertos_literal": 2})
    assert "| 30/30 (literal 20/30) |" in tabla_resumen_memoria(resultado)
    assert "| guardar_explicito | 4 | 4/4 (literal 2/4) |" in tabla_categorias_memoria(resultado)
