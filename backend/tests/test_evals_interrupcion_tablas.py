"""Tablas Markdown para resultados crudos del banco `interrupcion`."""

from __future__ import annotations

from typing import Any

from evals.tablas import tablas_markdown


def _resultado() -> dict[str, Any]:
    tiempos = {
        "deteccion_inicio_ms": {"n": 9, "p50": 1183.66, "p95": 1447.68},
        "envio_fin_voz_ms": {"n": 9, "p50": 971.6, "p95": 2038.04},
    }
    return {
        "schema_version": 1,
        "modo": "fake",
        "proveedor": "fake",
        "banco": {"id": "interrupcion", "version": 1, "sha256": "a" * 64, "n": 9},
        "resumen": {
            "n": 9,
            "passed": 9,
            "fallidos": 0,
            "vad": {
                "falsos_positivos": 0,
                "falsos_negativos": 1,
                "falsos_negativos_documentados": 1,
            },
            "interrupcion": {
                "n": 2,
                "interrupciones_con_audio_sonando": 1,
                "audio_detenido": 1,
                "porcentaje_audio_detenido": 1.0,
                "persistidas_interrumpido": 2,
                "porcentaje_persistido_interrumpido": 1.0,
                "contexto_conservado": 2,
                "porcentaje_contexto_conservado": 1.0,
            },
            "tiempos_ms": tiempos,
            "por_categoria": {
                "manos_libres": {"n": 3, "passed": 3},
                "interrupcion_hablando": {"n": 1, "passed": 1},
            },
        },
    }


def test_tablas_markdown_despacha_resultado_interrupcion() -> None:
    texto = tablas_markdown(_resultado())
    lineas = texto.splitlines()
    assert lineas[0] == (
        "| Modo | Banco | N | OK | FP VAD | FN VAD | Audio detenido "
        "| Persistido interrumpido | Contexto conservado "
        "| Detección p50/p95 (ms) | Envío p50/p95 (ms) |"
    )
    fila = lineas[2]
    assert "fake (determinista)" in fila
    assert "interrupcion v1" in fila
    assert "| 9 | 9/9 | 0 | 1 (1 doc.) |" in fila
    assert "1/1 (100.0 %)" in fila
    assert "2/2 (100.0 %)" in fila
    assert "1183.7 / 1447.7" in fila
    assert "971.6 / 2038.0" in fila
    assert "| Categoría | N | OK |" in texto
    assert "| manos_libres | 3 | 3/3 |" in texto
    assert "| interrupcion_hablando | 1 | 1/1 |" in texto


def test_tablas_markdown_interrupcion_sin_datos_no_falla() -> None:
    texto = tablas_markdown({"modo": "fake", "banco": {"id": "interrupcion", "version": 1}})
    assert "interrupcion v1" in texto
    assert "| 0 | 0/0 |" in texto
    assert "—" in texto
