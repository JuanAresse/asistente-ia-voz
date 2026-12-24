"""Pruebas del generador y verificador del reporte consolidado de evals."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

from evals.cli import main
from evals.esquema import BANCOS_DIR, cargar_banco
from evals.latencia import construir_resultado_latencia
from evals.reporte import generar_reporte, seleccionar_resultados
from evals.resultados import RESULTADOS_DIR, guardar_resultado
from evals.tablas import tablas_markdown

RAIZ = Path(__file__).resolve().parents[2]
DOCUMENTO = RAIZ / "docs" / "evaluacion-voz.md"


def _ruta_comando(ruta: Path) -> str:
    texto = str(ruta)
    if any(character.isspace() for character in texto):
        return f'"{texto}"'
    return texto


def _tool_calling_fake() -> dict[str, Any]:
    stats = {
        "n": 4,
        "aciertos": 3,
        "exactitud": 0.75,
        "ic95_wilson": [0.3006, 0.9544],
        "latencia_ms": {"p50": 1111.11, "p95": 2222.22},
        "pasos_medios": 2.0,
        "tokens": {"entrada": 40, "salida": 20, "total": 60, "disponible": True},
        "costo_usd": None,
        "tasa_error": 0.0,
        "errores": 0,
    }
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
        "configuracion": {
            "semilla": 0,
            "repeticiones": 1,
            "max_casos": None,
            "presupuesto_max_usd": None,
        },
        "resumen": stats,
        "por_categoria": {"sin_herramienta": stats},
        "casos": [
            {
                "id": "tc-x",
                "categoria": "sin_herramienta",
                "passed": False,
                "estado": "ok",
                "error": None,
                "errores": ["Herramientas esperadas [], observadas ['clima']"],
            }
        ],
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
        **datos["resumen"],
        "n": 2,
        "aciertos": 1,
        "exactitud": 0.5,
        "ic95_wilson": [0.0945, 0.9055],
        "tokens": {"entrada": 20, "salida": 10, "total": 30, "disponible": True},
        "costo_usd": 0.0012,
    }
    datos["por_categoria"] = {"sin_herramienta": datos["resumen"]}
    datos["configuracion"] = {
        "semilla": 0,
        "repeticiones": 1,
        "max_casos": None,
        "presupuesto_max_usd": 0.5,
    }
    return datos


def _memoria_fake() -> dict[str, Any]:
    stats = {
        "n": 2,
        "aciertos": 2,
        "exactitud": 1.0,
        "ic95_wilson": [0.3424, 1.0],
        "latencia_inyeccion_ms": {"p50": 701.66, "p95": 805.37},
        "tasa_error": 0.0,
        "errores": 0,
    }
    return {
        "schema_version": 1,
        "fecha": "2027-01-01T01:00:00+00:00",
        "commit": "cccc3333",
        "modo": "fake",
        "proveedor": "fake",
        "modelos": {
            "chat": "fake-model",
            "stt": "fake-stt",
            "tts": "fake-tts",
            "embeddings": "fake-embeddings",
        },
        "banco": {"id": "memoria", "version": 1, "sha256": "b" * 64, "n": 2},
        "configuracion": {
            "semilla": 0,
            "repeticiones": 1,
            "max_casos": None,
            "presupuesto_max_usd": None,
        },
        "resumen": stats,
        "por_categoria": {"guardar_explicito": stats},
        "contaminacion_perfiles": 0,
        "duplicados_residuales": 0,
        "latencia_inyeccion_ms": {"p50": 701.66, "p95": 805.37},
        "casos": [],
    }


def _latencia_fake(total_ms: float = 1000.0) -> dict[str, Any]:
    banco = cargar_banco(BANCOS_DIR / "latencia.json")

    def caso(
        categoria: str, estado: str, total: float, primer_audio: float | None
    ) -> dict[str, Any]:
        return {
            "id": f"lat-{categoria}",
            "categoria": categoria,
            "repeticion": 0,
            "passed": True,
            "estado": estado,
            "stt_ms": 100.0,
            "contexto_ms": 50.0,
            "primer_delta_ms": 20.0 if estado != "fallido" else None,
            "tts_ms": 30.0 if estado != "fallido" else None,
            "primer_audio_ms": primer_audio,
            "total_ms": total,
            "tokens": {"entrada": 10, "salida": 6, "total": 16, "disponible": True},
            "costo_usd": None,
        }

    casos = [
        caso("sin_herramienta", "completado", total_ms, 500.0),
        caso("interrumpido", "interrumpido", total_ms, 500.0),
        caso("fallido", "fallido", total_ms / 2, None),
    ]
    return construir_resultado_latencia(
        banco=banco,
        modo="fake",
        semilla=0,
        repeticiones=1,
        max_casos=None,
        casos=casos,
        fecha="2027-01-01T02:00:00+00:00",
        commit="dddd4444",
        condiciones={"sistema_operativo": "Linux-Test", "base_datos": {"motor": "PostgreSQL"}},
    )


def _latencia_real() -> dict[str, Any]:
    banco = cargar_banco(BANCOS_DIR / "latencia.json")

    def caso(
        categoria: str, estado: str, total: float, primer_audio: float | None
    ) -> dict[str, Any]:
        return {
            "id": f"lat-{categoria}",
            "categoria": categoria,
            "repeticion": 0,
            "passed": True,
            "estado": estado,
            "error": {"tipo": "proveedor", "codigo": "proveedor_no_disponible"}
            if estado == "fallido"
            else None,
            "errores": [],
            "grader_literal": {"passed": True, "errores": []},
            "criterio_grader": "equivalencia-latencia-real-v1",
            "stt_ms": 120.0,
            "contexto_ms": 150.0,
            "primer_delta_ms": 800.0 if estado != "fallido" else None,
            "tts_ms": 40.0 if estado != "fallido" else None,
            "primer_audio_ms": primer_audio,
            "total_ms": total,
            "tokens": {"entrada": 500, "salida": 30, "total": 530, "disponible": True},
            "costo_usd": 0.003 if estado != "fallido" else 0.0003,
        }

    casos = [
        caso("sin_herramienta", "completado", 1500.0, 1300.0),
        caso("interrumpido", "interrumpido", 1600.0, 1400.0),
        caso("fallido", "fallido", 900.0, None),
    ]
    condiciones = {
        "sistema_operativo": "Linux-Test",
        "base_datos": {"motor": "PostgreSQL con pgvector", "host": "localhost", "puerto": 5433},
        "red": {
            "proveedor": "OpenCode Go",
            "upstream_base_url": "https://opencode.ai/inference/go/openai/v1",
            "audio": "STT/TTS falsos deterministas locales",
        },
        "nota_tiempos": "chat y embeddings reales contra OpenCode Go; audio simulado",
    }
    uso_proveedor = {
        "totales": {
            "llamadas": 12,
            "llamadas_upstream": 5,
            "llamadas_locales": 7,
            "tokens": {"entrada": 1500, "salida": 90, "total": 1590, "disponible": True},
            "list_cost_usd": 0.0061,
            "costo_usd": 0.0061,
            "billing_source": "go-plus",
            "presupuesto_max_usd": 0.5,
        }
    }
    return construir_resultado_latencia(
        banco=banco,
        modo="opencode-go",
        semilla=0,
        repeticiones=1,
        max_casos=None,
        casos=casos,
        fecha="2027-01-02T02:00:00+00:00",
        commit="eeee5555",
        condiciones=condiciones,
        proveedor="opencode-go",
        modelos={
            "chat": "deepseek-v4.1-flash",
            "stt": "fake-determinista",
            "tts": "fake-determinista",
            "embeddings": "text-embedding-3-small",
        },
        presupuesto_max_usd=0.5,
        tabla_precios={
            "fecha": "2026-12-21",
            "fuente": "docs/opencode-go.md",
            "moneda": "USD",
            "unidad": "usd_por_millon_tokens",
            "modelo_chat": "deepseek-v4.1-flash",
            "base_calculo": "usage.opencode.list_cost (OpenCode Go)",
        },
        uso_proveedor=uso_proveedor,
        configuracion_extra={
            "audio": "fake-determinista",
            "tope_salida_tokens": 4096,
            "upstream_base_url": "https://opencode.ai/inference/go/openai/v1",
        },
    )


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


def test_reporte_versionado_coincide_con_json_crudos() -> None:
    assert DOCUMENTO.read_text(encoding="utf-8") == generar_reporte()


def test_cli_reporte_verificar_sobre_documento_versionado() -> None:
    assert main(["reporte", "--verificar"]) == 0


def test_reporte_deriva_bancos_condiciones_y_tablas_de_los_json() -> None:
    reporte = generar_reporte()
    seleccionados = seleccionar_resultados(RESULTADOS_DIR)
    assert seleccionados
    assert "## Problema" in reporte
    assert "## Método" in reporte
    assert "## Bancos" in reporte
    assert "## Condiciones por corrida" in reporte
    assert "## Tool calling" in reporte
    assert "## Memoria" in reporte
    assert "## Interrupción y Manos libres" in reporte
    assert "## Latencia y costo" in reporte
    assert "## Qué prueba y qué NO prueba cada modo" in reporte
    assert "## Análisis de fallos" in reporte
    assert "## Límites" in reporte
    assert "## Reproducción" in reporte
    assert "../backend/evals/README.md" in reporte
    assert "adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md" in reporte

    for (banco_id, _modo), resultado in seleccionados.items():
        sha = resultado["banco"]["sha256"]
        assert f"`{sha}`" in reporte, banco_id
        assert resultado["fecha"] in reporte, banco_id
        assert resultado["commit"] in reporte, banco_id
        assert tablas_markdown(resultado) in reporte, banco_id
        archivo_banco = BANCOS_DIR / f"{banco_id}.json"
        if archivo_banco.exists():
            assert f"../backend/evals/bancos/{banco_id}.json" in reporte


def test_reporte_fila_bancos_usa_metadatos_actuales_o_historicos_completos(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    bancos_dir = tmp_path / "bancos"
    bancos_dir.mkdir()
    banco_actual = {
        "schema_version": 1,
        "banco": "tool_calling",
        "version": 2,
        "n": 7,
        "manifiesto": {
            "algoritmo": "sha256",
            "sha256": "f" * 64,
            "n_casos": 7,
            "categorias": ["categoria_nueva_a", "categoria_nueva_b"],
        },
    }
    (bancos_dir / "tool_calling.json").write_text(
        json.dumps(banco_actual, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    reporte = generar_reporte(directorio, bancos_dir)

    fila_actual = (
        "| [`tool_calling`](../backend/evals/bancos/tool_calling.json) | 2 | "
        f"`{'f' * 64}` | 7 | categoria_nueva_a, categoria_nueva_b |"
    )
    assert fila_actual in reporte
    bloque_tool = reporte.split("## Tool calling", 1)[1].split("## Memoria", 1)[0]
    assert "banco `tool_calling` v1" in bloque_tool
    assert f"`{'a' * 64}`" in bloque_tool
    assert "N=4" in bloque_tool
    # Sin archivo de banco actual, la fila usa los metadatos históricos como unidad.
    assert f"| `memoria` | 1 | `{'b' * 64}` | 2 | — |" in reporte


def test_reporte_latencia_incluye_sha_historico_si_el_banco_actual_difiere(
    tmp_path: Path,
) -> None:
    directorio = tmp_path / "resultados"
    directorio.mkdir()
    resultado = _latencia_fake()
    resultado["banco"] = {"id": "latencia", "version": 1, "sha256": "1" * 64, "n": 6}
    (directorio / "20270101-020000-latencia-fake.json").write_text(
        json.dumps(resultado, ensure_ascii=False), encoding="utf-8"
    )
    bancos_dir = tmp_path / "bancos latencia"
    bancos_dir.mkdir()
    banco_actual = {
        "schema_version": 1,
        "banco": "latencia",
        "version": 2,
        "n": 7,
        "manifiesto": {
            "algoritmo": "sha256",
            "sha256": "2" * 64,
            "n_casos": 7,
            "categorias": ["actual_a", "actual_b"],
        },
    }
    (bancos_dir / "latencia.json").write_text(
        json.dumps(banco_actual, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    reporte = generar_reporte(directorio, bancos_dir)

    fila_actual = (
        "| [`latencia`](../backend/evals/bancos/latencia.json) | 2 | "
        f"`{'2' * 64}` | 7 | actual_a, actual_b |"
    )
    assert fila_actual in reporte
    seccion = reporte.split("## Latencia y costo", 1)[1].split("\n## ", 1)[0]
    assert f"**SHA-256 histórico del banco en esta corrida:** `{'1' * 64}`" in seccion
    assert f"(el banco actual `latencia.json` tiene manifiesto `{'2' * 64}`" in seccion
    assert "banco `latencia` v1" in seccion
    ruta_latencia_cmd = _ruta_comando(bancos_dir / "latencia.json")
    assert (
        "- **Comando reproducible (rerun con el banco actual, no con la revisión "
        "histórica):** "
        f"`python -m evals run --banco {ruta_latencia_cmd} "
        "--modo fake --repeticiones 1`"
    ) in seccion
    assert "**Para reproducir la corrida histórica:**" in seccion
    assert ("creá un worktree/checkout aislado en el commit de la corrida `dddd4444`") in seccion
    assert "`git worktree add --detach ../vox-latencia-historico dddd4444`" in seccion
    assert "banco y el runner coinciden con la corrida" in seccion
    assert "no corras el arnés actual sobre un banco viejo" in seccion
    assert "`python -m evals validar --banco latencia`" in seccion
    assert f"`sha256={'1' * 64}`" in seccion


def test_reporte_comandos_usan_banco_seleccionado_con_bancos_dir_custom(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    for nombre_dir in ("bancos_custom", "bancos custom"):
        bancos_dir = tmp_path / nombre_dir
        bancos_dir.mkdir()
        for nombre in (
            "tool_calling.json",
            "memoria.json",
            "latencia.json",
            "interrupcion.json",
        ):
            shutil.copy(BANCOS_DIR / nombre, bancos_dir / nombre)

        reporte = generar_reporte(directorio, bancos_dir)

        ruta_tool = bancos_dir / "tool_calling.json"
        ruta_memoria = bancos_dir / "memoria.json"
        ruta_latencia = bancos_dir / "latencia.json"
        ruta_tool_cmd = _ruta_comando(ruta_tool)
        ruta_memoria_cmd = _ruta_comando(ruta_memoria)
        ruta_latencia_cmd = _ruta_comando(ruta_latencia)
        assert (
            f"`python -m evals run --banco {ruta_tool_cmd} --modo fake --repeticiones 1`" in reporte
        )
        assert (
            f"`python -m evals run --banco {ruta_memoria_cmd} --modo fake --repeticiones 1`"
            in reporte
        )
        assert (
            f"`python -m evals run --banco {ruta_latencia_cmd} --modo fake --repeticiones 1`"
            in reporte
        )
        if " " in str(bancos_dir):
            assert f'"{ruta_tool}"' in reporte
        else:
            assert f'"{ruta_tool}"' not in reporte
        bloque_tool = reporte.split("## Tool calling", 1)[1].split("## Memoria", 1)[0]
        bloque_tool_fake = bloque_tool.split("### Tool calling — corrida real", 1)[0]
        assert f"--banco {ruta_tool_cmd} " in bloque_tool_fake
        assert "--banco tool_calling " not in bloque_tool_fake
        seccion_int = reporte.split("## Interrupción y Manos libres", 1)[1].split("\n## ", 1)[0]
        assert "el arnés de navegador usa la ruta fija" in seccion_int
        assert "no el banco seleccionado por `--bancos`" in seccion_int
        assert str(bancos_dir / "interrupcion.json") in seccion_int
        assert "backend/evals/bancos/interrupcion.json" in seccion_int


def test_reporte_bancos_custom_parcial_no_emite_rutas_inexistentes(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    bancos_dir = tmp_path / "solo_tool_calling"
    bancos_dir.mkdir()
    shutil.copy(BANCOS_DIR / "tool_calling.json", bancos_dir / "tool_calling.json")

    reporte = generar_reporte(directorio, bancos_dir)

    ruta_tool_cmd = _ruta_comando(bancos_dir / "tool_calling.json")
    assert f"`python -m evals run --banco {ruta_tool_cmd} --modo fake --repeticiones 1`" in reporte
    for ausente in ("memoria", "latencia", "interrupcion"):
        assert str(bancos_dir / f"{ausente}.json") not in reporte
        assert f"`{ausente}.json`" in reporte
    assert "el directorio `--bancos` seleccionado" in reporte
    assert "no contiene" in reporte
    assert "`python -m evals run --banco memoria --modo fake --repeticiones 1`" in reporte
    assert "`python -m evals run --banco latencia --modo fake --repeticiones 1`" in reporte
    seccion_int = reporte.split("## Interrupción y Manos libres", 1)[1].split("\n## ", 1)[0]
    assert "`(cd frontend && npm run eval:interrupcion)`" in seccion_int
    assert "no contiene `interrupcion.json`" in seccion_int


def test_reporte_interrupcion_historica_marca_rerun_actual_y_como_restaurar(
    tmp_path: Path,
) -> None:
    directorio = tmp_path / "resultados"
    directorio.mkdir()
    shutil.copy(
        RESULTADOS_DIR / "20261222-011407-interrupcion-fake.json",
        directorio / "20261222-011407-interrupcion-fake.json",
    )

    reporte = generar_reporte(directorio, BANCOS_DIR)

    seccion = reporte.split("## Interrupción y Manos libres", 1)[1].split("\n## ", 1)[0]
    assert (
        "- **Comando reproducible (rerun con el banco actual, no con la revisión "
        "histórica):** `(cd frontend && npm run eval:interrupcion)` "
        "(resultado crudo `20261222-011407-interrupcion-fake.json`)"
    ) in seccion
    assert "**Para reproducir la corrida histórica" in seccion
    assert (
        "manifiesto `896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c`"
    ) in seccion
    assert "`python -m evals validar --banco interrupcion`" in seccion
    assert ("`sha256=896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c`") in seccion
    assert "worktree/checkout aislado" in seccion
    assert (
        "git worktree add --detach ../vox-interrupcion-historico "
        "efa39946fe2bb511755cd42895b87c96ef881f55"
    ) in seccion
    assert "6 `.etiquetas.json` en CRLF" in seccion
    assert (
        'python -c "from pathlib import Path; '
        "[p.write_bytes(p.read_bytes().replace(b'\\r\\n', b'\\n')"
        ".replace(b'\\n', b'\\r\\n')) "
        "for p in sorted(Path('frontend/e2e/fixtures').rglob('*.etiquetas.json'))]\""
    ) in seccion


def test_reporte_interrupcion_otro_hash_historico_no_convierte_etiquetas(
    tmp_path: Path,
) -> None:
    directorio = tmp_path / "resultados"
    directorio.mkdir()
    datos = json.loads(
        (RESULTADOS_DIR / "20261222-011407-interrupcion-fake.json").read_text(encoding="utf-8")
    )
    datos["banco"]["sha256"] = "f" * 64
    (directorio / "20261222-011407-interrupcion-fake.json").write_text(
        json.dumps(datos, ensure_ascii=False), encoding="utf-8"
    )

    reporte = generar_reporte(directorio, BANCOS_DIR)

    seccion = reporte.split("## Interrupción y Manos libres", 1)[1].split("\n## ", 1)[0]
    assert (
        "- **Comando reproducible (rerun con el banco actual, no con la revisión "
        "histórica):** `(cd frontend && npm run eval:interrupcion)` "
        "(resultado crudo `20261222-011407-interrupcion-fake.json`)"
    ) in seccion
    assert "**Para reproducir la corrida histórica de `interrupcion`:**" in seccion
    assert (
        "`git worktree add --detach ../vox-interrupcion-historico "
        "efa39946fe2bb511755cd42895b87c96ef881f55`"
    ) in seccion
    assert f"`{'f' * 64}`" in seccion
    assert "fixtures (WAV y `.etiquetas.json`)" in seccion
    assert "`python -m evals validar --banco interrupcion`" in seccion
    assert f"`sha256={'f' * 64}`" in seccion
    assert "CRLF" not in seccion
    assert "python -c" not in seccion
    assert "worktree/checkout aislado" in seccion


def test_reporte_comando_normal_cuando_el_hash_del_banco_coincide(tmp_path: Path) -> None:
    directorio = tmp_path / "resultados"
    directorio.mkdir()
    resultado = _latencia_fake()
    (directorio / "20270101-020000-latencia-fake.json").write_text(
        json.dumps(resultado, ensure_ascii=False), encoding="utf-8"
    )

    reporte = generar_reporte(directorio, BANCOS_DIR)

    seccion = reporte.split("## Latencia y costo", 1)[1].split("\n## ", 1)[0]
    assert (
        "- **Comando reproducible:** `python -m evals run --banco latencia --modo fake "
        "--repeticiones 1`"
    ) in seccion
    assert "rerun con el banco actual" not in seccion
    assert "Para reproducir la corrida histórica" not in seccion
    assert "SHA-256 histórico" not in seccion
    assert "worktree" not in seccion
    assert "git show" not in seccion


def test_reporte_muestra_pendientes_reales_cuando_no_hay_corridas_reales(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    reporte = generar_reporte(directorio, BANCOS_DIR)
    assert "pendiente de clave OpenCode Go" in reporte
    assert "pendiente de créditos OpenCode Console" in reporte
    assert "pendiente de la corrida real (ticket 06)" in reporte
    assert "python -m evals run --banco latencia --modo opencode-go" in reporte
    assert "--presupuesto-max-usd 0.5" in reporte


def test_reporte_incluye_latencia_real_con_costo_condiciones_y_sin_pendiente(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    datos = _latencia_real()
    ruta = directorio / "20270102-020000-latencia-opencode-go.json"
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")

    reporte = generar_reporte(directorio, BANCOS_DIR)
    seccion = reporte.split("## Latencia y costo", 1)[1].split("## Qué prueba", 1)[0]
    assert "Latencia y costo — opencode-go (real: chat+embeddings; audio falso)" in seccion
    assert "pendiente de la corrida real (ticket 06)" not in seccion
    assert "deepseek-v4.1-flash" in seccion
    assert "red: OpenCode Go" in reporte
    assert "https://opencode.ai/inference/go/openai/v1" in reporte
    assert "Costo**: total 0.0063 USD; medio por Turno 0.002100 USD." in seccion
    assert "usage.opencode.list_cost" in seccion
    assert "Uso del Proveedor (`usage.opencode`)" in seccion
    assert "`list_cost_usd`=0.0061" in seccion
    assert "`billing_source`=go-plus" in seccion
    assert "En Latencia `opencode-go` hay 1 repeticiones por escenario" in reporte
    # Cambiar el costo en el JSON cambia el texto del reporte (sin cifras fijas).
    datos["resumen"]["costo_usd"] = 0.02
    datos["resumen"]["costo_medio_usd"] = 0.006667
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    reporte2 = generar_reporte(directorio, BANCOS_DIR)
    seccion2 = reporte2.split("## Latencia y costo", 1)[1].split("## Qué prueba", 1)[0]
    assert "Costo**: total 0.0200 USD; medio por Turno 0.006667 USD." in seccion2
    assert "Costo**: total 0.0063 USD" not in seccion2


def test_reporte_muestra_escenarios_excluidos_de_latencia_real_si_los_hay(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico(tmp_path)
    datos = _latencia_real()
    datos["configuracion"]["escenarios_excluidos"] = ["interrumpido"]
    datos["configuracion"]["motivos_exclusion"] = {
        "interrumpido": "no reproducible de forma determinista"
    }
    (directorio / "20270102-020000-latencia-opencode-go.json").write_text(
        json.dumps(datos, ensure_ascii=False), encoding="utf-8"
    )
    reporte = generar_reporte(directorio, BANCOS_DIR)
    seccion = reporte.split("## Latencia y costo", 1)[1].split("## Qué prueba", 1)[0]
    assert (
        "**Escenarios excluidos**: `interrumpido`: no reproducible de forma determinista."
        in seccion
    )
    bloque_real = seccion.split("### Latencia y costo — opencode-go", 1)[1]
    assert "Escenarios excluidos: `interrumpido`" in bloque_real.split("**Lectura derivada")[0]
    assert "generar con `python -m evals reporte`" not in seccion


def test_reporte_incluye_corrida_real_cuando_existe(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    antes = generar_reporte(directorio, BANCOS_DIR)
    seccion_antes = antes.split("## Tool calling", 1)[1].split("## Memoria", 1)[0]
    assert "50.0 %" not in seccion_antes
    assert "| opencode-go (real: chat+embeddings; audio falso) |" not in seccion_antes
    (directorio / "20270102-000000-tool_calling-opencode-go.json").write_text(
        json.dumps(_tool_calling_real(), ensure_ascii=False), encoding="utf-8"
    )
    despues = generar_reporte(directorio, BANCOS_DIR)
    seccion = despues.split("## Tool calling", 1)[1].split("## Memoria", 1)[0]
    assert "opencode-go" in seccion
    assert "bbbb2222" in seccion
    assert "50.0 %" in seccion
    assert "deepseek-v4.1-flash" in despues
    assert tablas_markdown(_tool_calling_real()) in despues
    # La sección de Memoria sigue con su pendiente real, y Tool calling ya no.
    seccion_memoria = despues.split("## Memoria", 1)[1].split("## Interrupción y Manos libres", 1)[
        0
    ]
    assert "pendiente de clave OpenCode Go" in seccion_memoria
    assert "pendiente de clave OpenCode Go" not in seccion


def test_reporte_deriva_las_cifras_de_los_json_sin_valores_fijos(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    ruta_latencia = directorio / "20270101-020000-latencia-fake.json"
    primero = generar_reporte(directorio, BANCOS_DIR)
    assert "500.0 / 500.0" in primero
    assert "1000.0 / 1000.0" in primero

    datos = json.loads(ruta_latencia.read_text(encoding="utf-8"))
    datos["resumen"]["etapas_ms"]["total_ms"]["p50"] = 987.0
    ruta_latencia.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    segundo = generar_reporte(directorio, BANCOS_DIR)
    assert "987.0 / 1000.0" in segundo
    assert "987.0 / 1000.0" not in primero

    # Cambiar un número del JSON de tool_calling cambia la tabla del reporte.
    ruta_tool = directorio / "20270101-000000-tool_calling-fake.json"
    datos_tool = json.loads(ruta_tool.read_text(encoding="utf-8"))
    datos_tool["resumen"]["exactitud"] = 0.25
    datos_tool["resumen"]["aciertos"] = 1
    datos_tool["por_categoria"]["sin_herramienta"] = datos_tool["resumen"]
    ruta_tool.write_text(json.dumps(datos_tool, ensure_ascii=False), encoding="utf-8")
    tercero = generar_reporte(directorio, BANCOS_DIR)
    assert "25.0 %" in tercero
    assert "75.0 %" in primero


def test_reporte_incluye_analisis_de_fallos_y_latencia_derivada(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    reporte = generar_reporte(directorio, BANCOS_DIR)
    seccion_fallos = reporte.split("## Análisis de fallos", 1)[1].split("## Límites", 1)[0]
    assert "tc-x" in seccion_fallos
    assert "fallido" in seccion_fallos.lower()
    seccion_latencia = reporte.split("## Latencia y costo", 1)[1].split("## Qué prueba", 1)[0]
    assert "overhead propio" in seccion_latencia.lower()
    assert "500.0 / 500.0" in seccion_latencia
    assert "1000.0 / 1000.0" in seccion_latencia
    assert "Tasa de error" in seccion_latencia or "tasa de error" in seccion_latencia
    assert "no disponible" in seccion_latencia.lower()

    datos = json.loads((directorio / "20270101-020000-latencia-fake.json").read_text("utf-8"))
    assert datos["resumen"]["costo_usd"] is None


def test_cli_reporte_escribe_y_verifica(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    salida = tmp_path / "evaluacion.md"
    codigo = main(
        [
            "reporte",
            "--resultados",
            str(directorio),
            "--bancos",
            str(BANCOS_DIR),
            "--salida",
            str(salida),
        ]
    )
    assert codigo == 0
    esperado = generar_reporte(directorio, BANCOS_DIR)
    assert salida.read_text(encoding="utf-8") == esperado
    assert (
        main(
            [
                "reporte",
                "--resultados",
                str(directorio),
                "--bancos",
                str(BANCOS_DIR),
                "--salida",
                str(salida),
                "--verificar",
            ]
        )
        == 0
    )
    salida.write_text(esperado + "\nmanipulado\n", encoding="utf-8")
    assert (
        main(
            [
                "reporte",
                "--resultados",
                str(directorio),
                "--bancos",
                str(BANCOS_DIR),
                "--salida",
                str(salida),
                "--verificar",
            ]
        )
        == 1
    )
    # Reescritura explícita y verificación posterior.
    assert (
        main(
            [
                "reporte",
                "--resultados",
                str(directorio),
                "--bancos",
                str(BANCOS_DIR),
                "--salida",
                str(salida),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "reporte",
                "--resultados",
                str(directorio),
                "--bancos",
                str(BANCOS_DIR),
                "--salida",
                str(salida),
                "--verificar",
            ]
        )
        == 0
    )


def test_reporte_muestra_condiciones_no_registradas_sin_inventar(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    reporte = generar_reporte(directorio, BANCOS_DIR)
    assert "no registrada en el crudo (corrida anterior al campo)" in reporte
    assert "Condiciones conocidas de la sesión de ejecución local" not in reporte
    assert "Windows 11 10.0.26300 x64" not in reporte
    seccion = reporte.split("## Condiciones por corrida", 1)[1].split("## Tool calling", 1)[0]
    assert seccion.count("no registrada en el crudo (corrida anterior al campo)") >= 2


def _interrupcion_sintetica(
    *,
    p50_parada: float,
    p50_cancel: float,
    p95_parada: float | None = None,
    p95_cancel: float | None = None,
    condiciones: dict[str, Any] | None = None,
) -> dict[str, Any]:
    datos: dict[str, Any] = json.loads(
        (RESULTADOS_DIR / "20261222-011407-interrupcion-fake.json").read_text(encoding="utf-8")
    )
    datos["fecha"] = "2027-01-01T03:00:00.000Z"
    datos["commit"] = "ffff6666ffff6666ffff6666ffff6666ffff6666"
    tiempos = datos["resumen"]["tiempos_ms"]
    tiempos["interrupcion_escuchando_a_parada_cliente_ms"] = {
        "n": 1,
        "p50": p50_parada,
        "p95": p50_parada if p95_parada is None else p95_parada,
    }
    tiempos["interrupcion_escuchando_a_cancel_enviado_ms"] = {
        "n": 2,
        "p50": p50_cancel,
        "p95": p50_cancel if p95_cancel is None else p95_cancel,
    }
    if condiciones is None:
        datos.pop("condiciones", None)
    else:
        datos["condiciones"] = condiciones
    return datos


def _directorio_sintetico_sin_nota(tmp_path: Path) -> Path:
    directorio = tmp_path / "resultados_otros"
    directorio.mkdir(parents=True)
    (directorio / "20270101-000000-tool_calling-fake.json").write_text(
        json.dumps(_tool_calling_fake(), ensure_ascii=False), encoding="utf-8"
    )
    (directorio / "20270101-010000-memoria-fake.json").write_text(
        json.dumps(_memoria_fake(), ensure_ascii=False), encoding="utf-8"
    )
    latencia = _latencia_fake()
    latencia.pop("condiciones", None)
    (directorio / "20270101-020000-latencia-fake.json").write_text(
        json.dumps(latencia, ensure_ascii=False), encoding="utf-8"
    )
    (directorio / "20270101-030000-interrupcion-fake.json").write_text(
        json.dumps(
            _interrupcion_sintetica(p50_parada=5.0, p50_cancel=6.0, p95_parada=5.5, p95_cancel=7.0),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return directorio


def test_reporte_sintetico_no_inventa_condiciones_historicas_ni_tiempos_negativos(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico_sin_nota(tmp_path)
    reporte = generar_reporte(directorio, BANCOS_DIR)
    assert "Condiciones conocidas de la sesión de ejecución local" not in reporte
    assert "Windows 11 10.0.26300 x64" not in reporte
    assert "AMD64 Family 23 Model 104" not in reporte
    assert "localhost:5433" not in reporte
    seccion = reporte.split("## Condiciones por corrida", 1)[1].split("## Tool calling", 1)[0]
    assert "no registrada en el crudo (corrida anterior al campo)" in seccion
    assert "Windows" not in seccion and "PostgreSQL" not in seccion
    assert "Nota sobre tiempos negativos" not in reporte
    assert "artefacto del anclaje RMS" not in reporte
    assert "-1.8" not in reporte and "-2.2" not in reporte


def test_reporte_usa_condiciones_del_json_sintetico_sin_atribuir_otras(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico_sin_nota(tmp_path)
    latencia = _latencia_fake()
    latencia["condiciones"] = {
        "sistema_operativo": "SO-Sintetico",
        "base_datos": {
            "motor": "PostgreSQL sintetica",
            "host": "db.invalid",
            "puerto": 1234,
            "base": "demo",
        },
    }
    (directorio / "20270101-020000-latencia-fake.json").write_text(
        json.dumps(latencia, ensure_ascii=False), encoding="utf-8"
    )
    reporte = generar_reporte(directorio, BANCOS_DIR)
    seccion = reporte.split("## Condiciones por corrida", 1)[1].split("## Tool calling", 1)[0]
    assert "SO-Sintetico" in seccion
    assert "PostgreSQL sintetica (db.invalid:1234/demo)" in seccion
    assert "Windows 11" not in seccion
    assert "localhost:5433" not in seccion


def test_reporte_nota_de_tiempos_negativos_sale_del_resultado_seleccionado(
    tmp_path: Path,
) -> None:
    directorio = _directorio_sintetico_sin_nota(tmp_path)
    sin_negativos = generar_reporte(directorio, BANCOS_DIR)
    assert "Nota sobre tiempos negativos" not in sin_negativos
    (directorio / "20270101-030000-interrupcion-fake.json").write_text(
        json.dumps(
            _interrupcion_sintetica(
                p50_parada=-5.5,
                p50_cancel=-7.25,
                p95_parada=-5.0,
                p95_cancel=-7.0,
            ),
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    con_negativos = generar_reporte(directorio, BANCOS_DIR)
    assert "Nota sobre tiempos negativos" in con_negativos
    assert "`interrupcion_escuchando_a_parada_cliente_ms` = -5.5 ms" in con_negativos
    assert "`interrupcion_escuchando_a_cancel_enviado_ms` = -7.25 ms" in con_negativos
    assert "artefacto del anclaje RMS a tramas de 32 ms" in con_negativos
    assert "-1.8" not in con_negativos and "-2.2" not in con_negativos


def test_reporte_versionado_muestra_nota_historica_y_tiempos_negativos_reales() -> None:
    reporte = generar_reporte()
    assert "Condiciones conocidas de la sesión de ejecución local" in reporte
    assert "Windows 11 10.0.26300 x64" in reporte
    assert "AMD64 Family 23 Model 104 (16 hilos)" in reporte
    assert "PostgreSQL con pgvector en `localhost:5433`" in reporte
    assert "a no están grabadas en esos dos JSON" not in reporte
    assert "pero no están grabadas en esos dos JSON." in reporte
    assert "`interrupcion_escuchando_a_parada_cliente_ms` = -1.8 ms" in reporte
    assert "`interrupcion_escuchando_a_cancel_enviado_ms` = -2.2 ms" in reporte
    assert "artefacto del anclaje RMS a tramas de 32 ms" in reporte


def test_reporte_nota_historica_solo_con_los_json_versionados_exactos(
    tmp_path: Path,
) -> None:
    parcial = _directorio_sintetico_sin_nota(tmp_path / "parcial")
    shutil.copy(
        RESULTADOS_DIR / "20261223-162527-latencia-opencode-go.json",
        parcial / "20261223-162527-latencia-opencode-go.json",
    )
    assert "Condiciones conocidas de la sesión de ejecución local" not in generar_reporte(
        parcial, BANCOS_DIR
    )

    completo = tmp_path / "completo"
    completo.mkdir()
    for nombre in (
        "20261222-002011-tool_calling-fake.json",
        "20261223-154537-tool_calling-opencode-go.json",
        "20261222-001136-memoria-fake.json",
        "20261223-160435-memoria-opencode-go.json",
        "20261223-162527-latencia-opencode-go.json",
    ):
        shutil.copy(RESULTADOS_DIR / nombre, completo / nombre)
    shutil.copy(
        parcial / "20270101-030000-interrupcion-fake.json",
        completo / "20270101-030000-interrupcion-fake.json",
    )
    reporte = generar_reporte(completo, BANCOS_DIR)
    assert "Condiciones conocidas de la sesión de ejecución local" in reporte
    assert "Windows 11 10.0.26300 x64" in reporte


def test_reporte_muestra_comandos_reproducibles_con_configuracion_real() -> None:
    reporte = generar_reporte(RESULTADOS_DIR, BANCOS_DIR)
    seleccionados = seleccionar_resultados(RESULTADOS_DIR)
    for (banco_id, modo), resultado in seleccionados.items():
        if banco_id == "interrupcion":
            assert "(cd frontend && npm run eval:interrupcion)" in reporte
            continue
        configuracion = resultado["configuracion"]
        comando = f"python -m evals run --banco {banco_id} --modo {modo}"
        repeticiones = configuracion.get("repeticiones")
        if isinstance(repeticiones, int):
            comando += f" --repeticiones {repeticiones}"
        presupuesto = configuracion.get("presupuesto_max_usd")
        if presupuesto is not None:
            comando += f" --presupuesto-max-usd {presupuesto}"
        assert comando in reporte, (banco_id, modo, comando)
    for esperado in (
        "--banco tool_calling --modo opencode-go --repeticiones 2 --presupuesto-max-usd 2.0",
        "--banco memoria --modo opencode-go --repeticiones 1 --presupuesto-max-usd 2.0",
        "--banco latencia --modo opencode-go --repeticiones 5 --presupuesto-max-usd 0.5",
    ):
        assert esperado in reporte


def test_reporte_cambia_el_comando_si_cambia_la_configuracion_del_json(tmp_path: Path) -> None:
    directorio = _directorio_sintetico(tmp_path)
    datos = _latencia_real()
    datos["configuracion"]["repeticiones"] = 7
    datos["configuracion"]["presupuesto_max_usd"] = 1.25
    (directorio / "20270102-020000-latencia-opencode-go.json").write_text(
        json.dumps(datos, ensure_ascii=False), encoding="utf-8"
    )
    reporte = generar_reporte(directorio, BANCOS_DIR)
    assert (
        "--banco latencia --modo opencode-go --repeticiones 7 --presupuesto-max-usd 1.25" in reporte
    )


def test_reporte_privacidad_real_y_nota_de_tiempos_negativos() -> None:
    reporte = generar_reporte()
    assert "no contienen PII real, claves, cabeceras `Authorization`, audio ni vectores" in reporte
    assert "textos sintéticos de los escenarios" in reporte
    assert "`turn_metrics`" in reporte
    assert "texto de conversación ni contenido de Recuerdos" not in reporte
    assert "artefacto del anclaje RMS a tramas de 32 ms" in reporte
    assert "no un tiempo físico negativo" in reporte
    assert "-1.8" in reporte and "-2.2" in reporte
    assert "interrupcion_inicio_voz_a_*" in reporte


def test_readme_evals_sin_afirmaciones_obsoletas_de_resultados_reales() -> None:
    texto = (RAIZ / "backend" / "evals" / "README.md").read_text(encoding="utf-8")
    assert "0.13103231" in texto
    assert "0.110571" not in texto
    for nombre in (
        "20261223-154537-tool_calling-opencode-go.json",
        "20261223-160435-memoria-opencode-go.json",
        "20261223-162527-latencia-opencode-go.json",
    ):
        assert nombre in texto
    assert (
        "La corrida real de `latencia` (`--modo opencode-go`) y la de audio real "
        "(`opencode-console`) no se ejecutaron en esta sesión." not in texto
    )
    assert "sí está versionada en `resultados/20261223-162527-latencia-opencode-go.json`" in texto
    assert "artefacto del anclaje RMS a tramas de 32 ms" in texto
    assert "El JSON no guarda texto de conversación, audio ni Clave." not in texto
    assert "textos sintéticos de los escenarios" in texto
    assert "RESERVA_CONSERVADORA_USD_POR_MILLON" in texto


def test_seleccionar_resultados_toma_la_corrida_mas_reciente_por_banco_y_modo(
    tmp_path: Path,
) -> None:
    directorio = tmp_path / "resultados"
    directorio.mkdir()
    viejo = _tool_calling_fake()
    viejo["fecha"] = "2026-12-21T00:00:00+00:00"
    nuevo = copy.deepcopy(viejo)
    nuevo["fecha"] = "2026-12-22T00:00:00+00:00"
    (directorio / "20261221-000000-tool_calling-fake.json").write_text(
        json.dumps(viejo), encoding="utf-8"
    )
    (directorio / "20261222-000000-tool_calling-fake.json").write_text(
        json.dumps(nuevo), encoding="utf-8"
    )
    (directorio / "no-es-un-resultado.json").write_text('{"hola": 1}', encoding="utf-8")
    seleccion = seleccionar_resultados(directorio)
    assert set(seleccion) == {("tool_calling", "fake")}
    assert seleccion[("tool_calling", "fake")]["fecha"] == "2026-12-22T00:00:00+00:00"


def test_guardar_resultado_latencia_sigue_nombre_estable(tmp_path: Path) -> None:
    ruta = guardar_resultado(_latencia_fake(), resultados_dir=tmp_path)
    assert ruta.name.endswith("-latencia-fake.json")
    assert ruta.exists()
