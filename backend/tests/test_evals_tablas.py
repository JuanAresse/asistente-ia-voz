"""Pruebas del generador de tablas Markdown desde resultados crudos."""

from __future__ import annotations

import copy
from typing import Any

from evals.tablas import tabla_categorias, tabla_consolidada, tabla_resumen, tablas_markdown


def _stats() -> dict[str, Any]:
    return {
        "n": 1,
        "aciertos": 1,
        "exactitud": 1.0,
        "ic95_wilson": [0.2065, 1.0],
        "latencia_ms": {"p50": 12.5, "p95": 20.0},
        "pasos_medios": 2.0,
        "tokens": {"entrada": 22, "salida": 14, "total": 36, "disponible": True},
        "costo_usd": None,
        "tasa_error": 0.0,
        "errores": 0,
    }


def _resultado() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "modo": "fake",
        "banco": {"id": "tool_calling", "version": 1, "sha256": "abc", "n": 1},
        "resumen": _stats(),
        "por_categoria": {"una_herramienta": _stats()},
    }


def test_tabla_resumen_exacta() -> None:
    tabla = tabla_resumen(_resultado())
    assert tabla == "\n".join(
        [
            "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) "
            "| Pasos | Tokens (ent/sal) | Costo (USD) | Tasa de error |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
            "| fake (determinista) | tool_calling v1 | 1 | 1/1 | 100.0 % [20.7, 100.0] "
            "| 12.5 | 20.0 | 2.00 | 22/14 | no disponible | 0.0 % |",
        ]
    )


def test_tabla_categorias_exacta() -> None:
    tabla = tabla_categorias(_resultado())
    assert tabla == "\n".join(
        [
            "| Categoría | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) "
            "| Pasos | Costo (USD) |",
            "|---|---|---|---|---|---|---|---|",
            "| una_herramienta | 1 | 1/1 | 100.0 % [20.7, 100.0] | 12.5 | 20.0 | 2.00 "
            "| no disponible |",
        ]
    )


def test_tablas_markdown_combina_resumen_y_categorias() -> None:
    resultado = _resultado()
    assert tablas_markdown(resultado) == (
        tabla_resumen(resultado) + "\n\n" + tabla_categorias(resultado)
    )


def test_tabla_consolidada_con_varios_resultados_y_modos() -> None:
    primero = _resultado()
    segundo = copy.deepcopy(primero)
    segundo["modo"] = "opencode-go"
    segundo["banco"] = {"id": "memoria", "version": 2, "sha256": "def", "n": 30}
    segundo["resumen"].update(
        {
            "n": 2,
            "aciertos": 0,
            "exactitud": 0.0,
            "ic95_wilson": [0.0, 0.5615],
            "latencia_ms": {"p50": 30.0, "p95": None},
            "pasos_medios": 1.5,
            "tokens": {"entrada": None, "salida": None, "total": None, "disponible": False},
            "costo_usd": 0.0123,
            "tasa_error": 0.5,
            "errores": 1,
        }
    )
    tabla = tabla_consolidada([primero, segundo])
    lineas = tabla.splitlines()
    assert lineas[0].startswith("| Modo | Banco | N |")
    assert lineas[2].startswith("| fake (determinista) | tool_calling v1 | 1 | 1/1 |")
    assert lineas[3] == (
        "| opencode-go (real: chat+embeddings; audio falso) | memoria v2 | 2 | 0/2 "
        "| 0.0 % [0.0, 56.2] | 30.0 | — | 1.50 | no disponible | 0.0123 | 50.0 % |"
    )


def test_tabla_resumen_tolera_datos_ausentes() -> None:
    resultado = _resultado()
    resultado["resumen"] = {
        "n": 0,
        "aciertos": 0,
        "exactitud": 0.0,
        "ic95_wilson": [0.0, 1.0],
        "latencia_ms": {"p50": None, "p95": None},
        "pasos_medios": None,
        "tokens": {"entrada": None, "salida": None, "total": None, "disponible": False},
        "costo_usd": None,
        "tasa_error": 0.0,
        "errores": 0,
    }
    fila = tabla_resumen(resultado).splitlines()[2]
    assert "| 0/0 |" in fila
    assert "| — | — | — | no disponible | no disponible | 0.0 % |" in fila


def test_tabla_muestra_aciertos_literal_cuando_existe_criterio_de_equivalencia() -> None:
    resultado = _resultado()
    resultado["modo"] = "opencode-go"
    literal = {
        "aciertos_literal": 0,
        "exactitud_literal": 0.0,
        "ic95_wilson_literal": [0.0, 0.7935],
    }
    resultado["resumen"].update(literal)
    resultado["por_categoria"]["una_herramienta"].update(literal)
    assert "| 1/1 (literal 0/1) |" in tabla_resumen(resultado)
    assert "| 1/1 (literal 0/1) |" in tabla_categorias(resultado)


def test_cli_tablas_no_falla_si_stdout_no_codifica_unicode(tmp_path: Any, monkeypatch: Any) -> None:
    import io
    import json
    import sys

    from evals.cli import main

    resultado = _resultado()
    resultado["modo"] = "fake→"
    ruta = tmp_path / "resultado.json"
    ruta.write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")
    buffer = io.BytesIO()
    salida = io.TextIOWrapper(buffer, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", salida)
    assert main(["tablas", str(ruta)]) == 0
    salida.flush()
    assert b"fake" in buffer.getvalue()
