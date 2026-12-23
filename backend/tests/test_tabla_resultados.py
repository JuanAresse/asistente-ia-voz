"""Pruebas del generador de la tabla de resultados de los README (anti-invención)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from evals.cli import main
from evals.resultados import RESULTADOS_DIR
from evals.tabla_resultados import (
    MARCADOR_FIN,
    MARCADOR_INICIO,
    generar_bloque,
    generar_tabla,
)

RAIZ = Path(__file__).resolve().parents[2]


def _tool_calling_fake() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "fecha": "2027-01-01T00:00:00+00:00",
        "commit": "aaaa1111",
        "modo": "fake",
        "proveedor": "fake",
        "modelos": {
            "chat": "fake-model",
            "stt": "fake-stt",
            "tts": "fake-tts",
            "embeddings": "fake-embeddings",
        },
        "banco": {"id": "tool_calling", "version": 1, "sha256": "a" * 64, "n": 4},
        "configuracion": {"semilla": 0, "repeticiones": 1, "max_casos": None},
        "resumen": {
            "n": 4,
            "aciertos": 3,
            "exactitud": 0.75,
            "ic95_wilson": [0.3006, 0.9544],
            "latencia_ms": {"p50": 1111.11, "p95": 2222.22},
            "pasos_medios": 2.0,
            "costo_usd": None,
            "tasa_error": 0.0,
        },
        "por_categoria": {},
        "casos": [],
    }


def _tool_calling_real() -> dict[str, Any]:
    datos = _tool_calling_fake()
    datos["modo"] = "opencode-go"
    datos["proveedor"] = "opencode-go"
    datos["fecha"] = "2027-01-02T00:00:00+00:00"
    datos["commit"] = "bbbb2222"
    datos["modelos"] = {
        "chat": "deepseek-v4.1-flash",
        "stt": "fake-stt",
        "tts": "fake-tts",
        "embeddings": "text-embedding-3-small",
    }
    datos["resumen"] = {
        "n": 2,
        "aciertos": 1,
        "exactitud": 0.5,
        "ic95_wilson": [0.0945, 0.9055],
        "latencia_ms": {"p50": 900.0, "p95": 1200.0},
        "pasos_medios": 1.5,
        "costo_usd": 0.0012,
        "tasa_error": 0.0,
        "aciertos_literal": 0,
        "exactitud_literal": 0.0,
        "ic95_wilson_literal": [0.0, 0.7935],
    }
    return datos


def _memoria_fake() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "fecha": "2027-01-01T01:00:00+00:00",
        "commit": "cccc3333",
        "modo": "fake",
        "proveedor": "fake",
        "modelos": {"chat": "fake-model"},
        "banco": {"id": "memoria", "version": 1, "sha256": "b" * 64, "n": 2},
        "configuracion": {"semilla": 0, "repeticiones": 1, "max_casos": None},
        "resumen": {
            "n": 2,
            "aciertos": 2,
            "exactitud": 1.0,
            "ic95_wilson": [0.3424, 1.0],
            "latencia_inyeccion_ms": {"p50": 701.66, "p95": 805.37},
            "tasa_error": 0.0,
        },
        "por_categoria": {},
        "contaminacion_perfiles": 0,
        "duplicados_residuales": 0,
        "latencia_inyeccion_ms": {"p50": 701.66, "p95": 805.37},
        "casos": [],
    }


def _latencia_fake() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "fecha": "2027-01-01T02:00:00+00:00",
        "commit": "dddd4444",
        "modo": "fake",
        "proveedor": "fake",
        "modelos": {"chat": "fake-model"},
        "banco": {"id": "latencia", "version": 1, "sha256": "c" * 64, "n": 6},
        "configuracion": {"semilla": 0, "repeticiones": 1, "max_casos": None},
        "resumen": {
            "n": 6,
            "intentos": 6,
            "estados": {"completado": 4, "interrumpido": 0, "fallido": 2, "error": 0},
            "fallidos": 2,
            "interrupciones": 0,
            "errores": 0,
            "tasa_error": 0.3333,
            "tasa_error_ic95_wilson": [0.0979, 0.7],
            "primer_audio_ms": {"n": 4, "p50": 1234.56, "p95": 2345.67},
            "etapas_ms": {"total_ms": {"n": 6, "p50": 3000.0, "p95": 4000.0}},
            "tokens": {"entrada": 10, "salida": 5, "total": 15, "disponible": True},
            "costo_usd": None,
            "costo_medio_usd": None,
        },
        "por_escenario": {},
        "casos": [],
    }


def _latencia_real() -> dict[str, Any]:
    datos = _latencia_fake()
    datos["modo"] = "opencode-go"
    datos["proveedor"] = "opencode-go"
    datos["fecha"] = "2027-01-02T02:00:00+00:00"
    datos["commit"] = "eeee5555"
    datos["modelos"] = {"chat": "deepseek-v4.1-flash"}
    datos["resumen"] = {
        **datos["resumen"],
        "n": 10,
        "intentos": 10,
        "fallidos": 1,
        "tasa_error": 0.1,
        "tasa_error_ic95_wilson": [0.0179, 0.4042],
        "primer_audio_ms": {"n": 9, "p50": 1500.0, "p95": 2100.0},
        "costo_usd": 0.0042,
        "costo_medio_usd": 0.00042,
    }
    return datos


def _traza_ejemplo(spans: int = 2) -> dict[str, Any]:
    lista: list[dict[str, Any]] = [{"name": "invoke_agent Vox", "spanId": "1"}]
    for indice in range(1, spans):
        lista.append(
            {
                "name": f"span-{indice}",
                "spanId": str(indice + 1),
                "parentSpanId": "1",
            }
        )
    return {"resourceSpans": [{"scopeSpans": [{"spans": lista}]}]}


def _directorio_sintetico(tmp_path: Path) -> Path:
    directorio = tmp_path / "resultados"
    directorio.mkdir()
    (directorio / "20270101-000000-tool_calling-fake.json").write_text(
        json.dumps(_tool_calling_fake(), ensure_ascii=False), encoding="utf-8"
    )
    (directorio / "20270101-010000-memoria-fake.json").write_text(
        json.dumps(_memoria_fake(), ensure_ascii=False), encoding="utf-8"
    )
    (directorio / "20270101-020000-latencia-fake.json").write_text(
        json.dumps(_latencia_fake(), ensure_ascii=False), encoding="utf-8"
    )
    shutil.copy(
        RESULTADOS_DIR / "20261222-011407-interrupcion-fake.json",
        directorio / "20261222-011407-interrupcion-fake.json",
    )
    return directorio


def _traza_en(tmp_path: Path) -> Path:
    ruta = tmp_path / "traza-ejemplo.json"
    ruta.write_text(json.dumps(_traza_ejemplo(), ensure_ascii=False), encoding="utf-8")
    return ruta


def _readme_con_marcadores(cabecera: str) -> str:
    return f"{cabecera}\n\n{MARCADOR_INICIO}\nviejo\n{MARCADOR_FIN}\n\n## Final\n"


def test_tabla_es_deriva_figuras_de_los_json_y_tiene_entre_4_y_8_filas(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    traza = _traza_en(tmp_path)
    tabla = generar_tabla(directorio, traza, idioma="es")
    filas = [linea for linea in tabla.splitlines() if linea.startswith("|")]
    assert len(filas) >= 6  # cabecera + separador + 4..8 filas de datos
    datos = filas[2:]
    assert 4 <= len(datos) <= 8, f"la tabla debe tener 4-8 filas, tiene {len(datos)}"

    assert "| Métrica | Resultado | N | Modo y condiciones |" in tabla
    assert "fake: 3/4 · 75.0 % [30.1, 95.4] · 2.00 pasos" in tabla
    assert "fake: 2/2 · 100.0 % [34.2, 100.0] · contaminación 0 · duplicados 0" in tabla
    assert (
        "fake: 9/9 OK · FP 0 · FN 1 (1 doc.) · audio detenido 1/1 · persistido 2/2 "
        "· contexto conservado 2/2" in tabla
    )
    assert "fake: 1234.6 / 2345.7 ms" in tabla
    assert "fake: no disponible (modelos falsos sin tarifa verificada)" in tabla
    assert "fake: 33.3 % [9.8, 70.0] (2/6 Turnos fallidos)" in tabla
    assert "2 spans" in tabla and "invoke_agent Vox" in tabla
    # Modos reales ausentes: se marcan como pendientes, sin cifras inventadas.
    assert "opencode-go: pendiente de clave OpenCode Go" in tabla
    assert "pendiente de créditos OpenCode Console" not in tabla


def test_tabla_en_es_equivalente_en_estructura_y_cifras(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    traza = _traza_en(tmp_path)
    es = generar_tabla(directorio, traza, idioma="es")
    en = generar_tabla(directorio, traza, idioma="en")
    assert "| Metric | Result | N | Mode and conditions |" in en
    assert "fake: 3/4 · 75.0 % [30.1, 95.4] · 2.00 steps" in en
    assert "fake: 2/2 · 100.0 % [34.2, 100.0] · cross-profile contamination 0" in en
    assert "fake: 1234.6 / 2345.7 ms" in en
    assert "fake: not available (fake models have no verified tariff)" in en
    assert "fake: 33.3 % [9.8, 70.0] (2/6 failed Turns)" in en
    assert "opencode-go: pending OpenCode Go key" in en
    assert sum(1 for linea in es.splitlines() if linea.startswith("|")) == sum(
        1 for linea in en.splitlines() if linea.startswith("|")
    )


def test_tabla_incluye_corridas_reales_opencode_go_cuando_existen(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    traza = _traza_en(tmp_path)
    antes = generar_tabla(directorio, traza, idioma="es")
    assert "opencode-go: pendiente de clave OpenCode Go" in antes

    (directorio / "20270102-000000-tool_calling-opencode-go.json").write_text(
        json.dumps(_tool_calling_real(), ensure_ascii=False), encoding="utf-8"
    )
    (directorio / "20270102-020000-latencia-opencode-go.json").write_text(
        json.dumps(_latencia_real(), ensure_ascii=False), encoding="utf-8"
    )
    despues = generar_tabla(directorio, traza, idioma="es")
    assert (
        "opencode-go (deepseek-v4.1-flash): 1/2 · 50.0 % [9.5, 90.6] · 1.50 pasos · literal 0/2"
        in despues
    )
    assert "opencode-go (deepseek-v4.1-flash): 1500.0 / 2100.0 ms" in despues
    assert "opencode-go (deepseek-v4.1-flash): 0.000420 USD" in despues
    assert "opencode-go (deepseek-v4.1-flash): 10.0 % [1.8, 40.4] (1/10 Turnos fallidos)" in despues
    assert "4 (fake) · 2 (opencode-go)" in despues  # celda N de tool calling
    # Memoria sigue pendiente porque no hay resultado real suyo.
    seccion_memoria = [linea for linea in despues.splitlines() if linea.startswith("| Memoria ")]
    assert len(seccion_memoria) == 1
    assert "opencode-go: pendiente de clave OpenCode Go" in seccion_memoria[0]
    fila_tool_calling = next(
        linea for linea in despues.splitlines() if linea.startswith("| Tool calling ")
    )
    assert "opencode-go: pendiente de clave OpenCode Go" not in fila_tool_calling


def test_tabla_toma_la_corrida_mas_reciente_por_banco_y_modo_y_omite_otros_bancos(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    traza = _traza_en(tmp_path)
    nuevo = _tool_calling_fake()
    nuevo["fecha"] = "2027-02-01T00:00:00+00:00"
    nuevo["resumen"]["aciertos"] = 4
    nuevo["resumen"]["exactitud"] = 1.0
    nuevo["resumen"]["ic95_wilson"] = [0.5101, 1.0]
    (directorio / "20270201-000000-tool_calling-fake.json").write_text(
        json.dumps(nuevo, ensure_ascii=False), encoding="utf-8"
    )
    (directorio / "20270201-000000-desconocido-fake.json").write_text(
        json.dumps({"fecha": "2027-02-01", "modo": "fake", "banco": {"id": "otro"}}),
        encoding="utf-8",
    )
    tabla = generar_tabla(directorio, traza, idioma="es")
    assert "fake: 4/4 · 100.0 % [51.0, 100.0] · 2.00 pasos" in tabla
    assert "fake: 3/4" not in tabla
    assert "otro" not in tabla


def test_tabla_marca_pendiente_si_falta_un_banco_o_la_traza(tmp_path: Path) -> None:
    directorio = tmp_path / "resultados_vacios"
    directorio.mkdir()
    traza_ausente = tmp_path / "no-existe.json"
    tabla = generar_tabla(directorio, traza_ausente, idioma="es")
    assert tabla.count("sin resultado versionado") >= 4
    assert "sin traza de ejemplo" in tabla
    assert "pendiente de clave OpenCode Go" in tabla


def test_cli_tabla_resultados_escribe_actualiza_y_verifica_ambos_readmes(
    tmp_path: Path, capsys: Any
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    traza = _traza_en(tmp_path)
    readme_es = tmp_path / "README.md"
    readme_en = tmp_path / "README.en.md"
    readme_es.write_text(_readme_con_marcadores("# Vox"), encoding="utf-8")
    readme_en.write_text(_readme_con_marcadores("# Vox EN"), encoding="utf-8")
    argumentos = [
        "tabla-resultados",
        "--resultados",
        str(directorio),
        "--traza",
        str(traza),
        "--readme",
        str(readme_es),
        "--readme-en",
        str(readme_en),
    ]
    assert main(argumentos) == 0
    bloque_es = generar_bloque(directorio, traza, idioma="es")
    bloque_en = generar_bloque(directorio, traza, idioma="en")
    texto_es = readme_es.read_text(encoding="utf-8")
    texto_en = readme_en.read_text(encoding="utf-8")
    assert bloque_es in texto_es
    assert bloque_en in texto_en
    assert texto_es.startswith("# Vox\n")
    assert texto_es.endswith("## Final\n")
    assert "viejo" not in texto_es

    assert main([*argumentos, "--verificar"]) == 0
    assert "OK" in capsys.readouterr().out

    # Editar una cifra a mano debe hacer fallar la verificación.
    manipulado = texto_es.replace("3/4", "4/4")
    assert manipulado != texto_es
    readme_es.write_text(manipulado, encoding="utf-8")
    assert main([*argumentos, "--verificar"]) == 1
    assert "ERROR" in capsys.readouterr().err

    # Regenerar restaura el bloque y vuelve a verificar.
    assert main(argumentos) == 0
    assert main([*argumentos, "--verificar"]) == 0

    # Cambiar la tabla inglesa también debe fallar.
    readme_en.write_text(texto_en.replace("3/4", "99/100"), encoding="utf-8")
    assert main([*argumentos, "--verificar"]) == 1
    assert "README.en.md" in capsys.readouterr().err


def test_cli_tabla_resultados_falla_si_faltan_marcadores(tmp_path: Path, capsys: Any) -> None:
    directorio = _directorio_sintetico(tmp_path)
    traza = _traza_en(tmp_path)
    readme_es = tmp_path / "README.md"
    readme_en = tmp_path / "README.en.md"
    readme_es.write_text("# Sin marcadores\n", encoding="utf-8")
    readme_en.write_text(_readme_con_marcadores("# EN"), encoding="utf-8")
    argumentos = [
        "tabla-resultados",
        "--resultados",
        str(directorio),
        "--traza",
        str(traza),
        "--readme",
        str(readme_es),
        "--readme-en",
        str(readme_en),
    ]
    assert main([*argumentos, "--verificar"]) == 1
    assert "marcador" in capsys.readouterr().err.lower()
    assert main(argumentos) == 1
    assert "marcador" in capsys.readouterr().err.lower()
    assert readme_es.read_text(encoding="utf-8") == "# Sin marcadores\n"


def test_readmes_prosa_cifras_coinciden_con_json_crudos() -> None:
    from evals.reporte import seleccionar_resultados
    from evals.tabla_resultados import MARCADOR_FIN, MARCADOR_INICIO

    seleccion = seleccionar_resultados(RESULTADOS_DIR)
    tool_real = seleccion[("tool_calling", "opencode-go")]
    memoria_real = seleccion[("memoria", "opencode-go")]
    latencia_real = seleccion[("latencia", "opencode-go")]
    total = sum(
        float(seleccion[(banco, "opencode-go")]["uso_proveedor"]["totales"]["costo_usd"])
        for banco in ("tool_calling", "memoria", "latencia")
    )
    resumen_tool = tool_real["resumen"]
    resumen_mem = memoria_real["resumen"]
    resumen_lat = latencia_real["resumen"]
    figuras = [
        f"{resumen_tool['aciertos']}/{resumen_tool['n']}",
        f"{resumen_tool['aciertos_literal']}/{resumen_tool['n']}",
        f"{resumen_mem['aciertos']}/{resumen_mem['n']}",
        f"{resumen_mem['aciertos_literal']}/{resumen_mem['n']}",
        f"{resumen_lat['aciertos']}/{resumen_lat['n']}",
        f"{resumen_lat['aciertos_literal']}/{resumen_lat['n']}",
        f"USD {total:.4f}",
        f"USD {resumen_lat['costo_usd']:.4f}",
        f"USD {latencia_real['uso_proveedor']['totales']['costo_usd']:.4f}",
        f"{resumen_lat['primer_audio_ms']['p50']:.1f} ms",
        f"{resumen_lat['primer_audio_ms']['p95']:.1f} ms",
    ]
    assert f"{total:.8f}" == "0.13103231"
    for ruta in (RAIZ / "README.md", RAIZ / "README.en.md"):
        texto = ruta.read_text(encoding="utf-8")
        inicio = texto.index(MARCADOR_INICIO)
        fin = texto.index(MARCADOR_FIN, inicio) + len(MARCADOR_FIN)
        prosa = texto[:inicio] + texto[fin:]
        for figura in figuras:
            assert figura in prosa, f"{ruta.name}: falta la cifra {figura!r} en la prosa"
        assert "64/100" in prosa and "22/100" in prosa
        assert "8/30" in prosa and "2/30" in prosa
        assert "30/30" in prosa and "14/30" in prosa


def test_readmes_versionados_coinciden_con_la_tabla_generada() -> None:
    assert main(["tabla-resultados", "--verificar"]) == 0
    for ruta in (RAIZ / "README.md", RAIZ / "README.en.md"):
        texto = ruta.read_text(encoding="utf-8")
        assert texto.count(MARCADOR_INICIO) == 1
        assert texto.count(MARCADOR_FIN) == 1
