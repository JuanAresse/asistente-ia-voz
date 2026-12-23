"""Pruebas de punta a punta del arnés de evals (CLI/arnés → resultado crudo JSON)."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from evals.cli import main
from evals.esquema import BANCOS_DIR, cargar_banco, recalcular_manifiesto, sha256_banco
from evals.resultados import guardar_resultado

BACKEND = Path(__file__).resolve().parents[1]


def _escribir_banco(
    tmp_path: Path, casos: list[dict[str, Any]], nombre: str = "banco.json"
) -> Path:
    ruta = tmp_path / nombre
    banco = {
        "schema_version": 1,
        "banco": "tool_calling",
        "version": 1,
        "descripcion": "Banco sintético de prueba",
        "casos": casos,
    }
    ruta.write_text(json.dumps(banco, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    recalcular_manifiesto(ruta)
    return ruta


def _banco_tracer(tmp_path: Path, nombre: str = "tool_calling_tracer.json") -> Path:
    """Banco temporal con los 3 casos tracer originales para pruebas rápidas del CLI."""
    completo = cargar_banco(BANCOS_DIR / "tool_calling.json")
    ids_tracer = {
        "tc-001-una-herramienta-hora-fecha",
        "tc-002-dos-herramientas-nota-y-abrir-web",
        "tc-003-sin-herramienta-charla",
    }
    casos = [caso for caso in completo["casos"] if caso["id"] in ids_tracer]
    assert len(casos) == 3
    ruta = tmp_path / nombre
    banco = {
        "schema_version": 1,
        "banco": "tool_calling",
        "version": 1,
        "descripcion": "Banco tracer de 3 casos para pruebas del arnés",
        "casos": casos,
    }
    ruta.write_text(json.dumps(banco, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    recalcular_manifiesto(ruta)
    return ruta


def _caso_sin_herramienta(**cambios: Any) -> dict[str, Any]:
    caso: dict[str, Any] = {
        "id": "sintetico-1",
        "categoria": "sin_herramienta",
        "enunciado": "Hola",
        "esperado": {
            "herramientas": [],
            "sin_herramientas": True,
            "estado_turno": "completado",
            "pasos_max": 1,
            "texto_no_vacio": True,
        },
        "guion_fake": {"chat_replies": [{"texto": "Hola, soy Vox."}]},
    }
    caso.update(cambios)
    return caso


def test_cli_run_tracer_pasa_3_de_3_y_escribe_resultado_crudo(tmp_path: Path) -> None:
    ruta_banco = _banco_tracer(tmp_path)
    salida = tmp_path / "tracer.json"
    codigo = main(
        [
            "run",
            "--banco",
            str(ruta_banco),
            "--modo",
            "fake",
            "--salida",
            str(salida),
            "--semilla",
            "7",
        ]
    )
    assert codigo == 0
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))

    assert datos["schema_version"] == 1
    assert datos["modo"] == "fake"
    assert datos["proveedor"] == "fake"
    assert isinstance(datos["fecha"], str) and "T" in datos["fecha"]
    assert isinstance(datos["commit"], str) and datos["commit"]
    assert set(datos["modelos"]) == {"chat", "stt", "tts", "embeddings"}
    condiciones = datos["condiciones"]
    assert condiciones["plataforma"] == sys.platform
    assert condiciones["sistema_operativo"]
    assert condiciones["python"]
    assert condiciones["base_datos"]["host"] == "localhost"
    assert isinstance(condiciones["base_datos"]["puerto"], int)
    assert condiciones["base_datos"]["base"]
    condicion_serializada = json.dumps(condiciones, ensure_ascii=False)
    assert "vox:vox" not in condicion_serializada
    assert "password" not in condicion_serializada.lower()

    banco = cargar_banco(ruta_banco)
    assert datos["banco"] == {
        "id": "tool_calling",
        "version": 1,
        "sha256": sha256_banco(banco),
        "n": 3,
    }
    assert datos["configuracion"] == {
        "semilla": 7,
        "repeticiones": 1,
        "max_casos": None,
        "presupuesto_max_usd": None,
    }

    resumen = datos["resumen"]
    assert resumen["n"] == 3
    assert resumen["aciertos"] == 3
    assert resumen["exactitud"] == 1.0
    assert resumen["ic95_wilson"] == [0.4385, 1.0]
    assert resumen["tasa_error"] == 0.0
    assert resumen["errores"] == 0
    assert resumen["pasos_medios"] == 2.0
    assert resumen["costo_usd"] is None
    assert resumen["tokens"]["disponible"] is True
    assert resumen["tokens"]["entrada"] > 0
    assert resumen["tokens"]["salida"] > 0
    assert resumen["tokens"]["total"] == (
        resumen["tokens"]["entrada"] + resumen["tokens"]["salida"]
    )
    latencia = resumen["latencia_ms"]
    assert isinstance(latencia["p50"], float) and latencia["p50"] > 0
    assert isinstance(latencia["p95"], float) and latencia["p95"] >= latencia["p50"]

    assert set(datos["por_categoria"]) == {
        "una_herramienta",
        "multi_herramienta",
        "sin_herramienta",
    }
    for estadisticas in datos["por_categoria"].values():
        assert estadisticas["n"] == 1
        assert estadisticas["aciertos"] == 1
        assert estadisticas["exactitud"] == 1.0
        assert estadisticas["ic95_wilson"] == [0.2065, 1.0]
        assert estadisticas["tasa_error"] == 0.0

    assert len(datos["casos"]) == 3
    por_id = {caso["id"]: caso for caso in datos["casos"]}
    caso1 = por_id["tc-001-una-herramienta-hora-fecha"]
    assert caso1["passed"] is True
    assert caso1["estado"] == "ok"
    assert caso1["error"] is None
    assert caso1["errores"] == []
    assert caso1["repeticion"] == 0
    assert caso1["herramientas_esperadas"] == ["hora_fecha"]
    assert caso1["herramientas_llamadas"] == ["hora_fecha"]
    assert caso1["pasos"] == 2
    assert isinstance(caso1["latencia_ms"], float) and caso1["latencia_ms"] > 0
    assert caso1["turn_metrics"]["estado"] == "completado"
    assert caso1["turn_metrics"]["uso"]["disponible"] is True
    assert caso1["turn_metrics"]["pasos_herramientas"] == 2

    caso2 = por_id["tc-002-dos-herramientas-nota-y-abrir-web"]
    assert caso2["passed"] is True
    assert caso2["herramientas_esperadas"] == ["notas", "abrir_web"]
    assert caso2["herramientas_llamadas"] == ["notas", "abrir_web"]
    assert caso2["pasos"] == 3

    caso3 = por_id["tc-003-sin-herramienta-charla"]
    assert caso3["passed"] is True
    assert caso3["herramientas_esperadas"] == []
    assert caso3["herramientas_llamadas"] == []
    assert caso3["pasos"] == 1

    texto = salida.read_text(encoding="utf-8")
    assert "sk-evals-ficticia" not in texto
    assert "authorization" not in texto.lower()


def test_dos_corridas_en_fake_dan_los_mismos_aciertos_y_conteos(tmp_path: Path) -> None:
    ruta_banco = _banco_tracer(tmp_path)
    salida_a = tmp_path / "a.json"
    salida_b = tmp_path / "b.json"
    assert main(["run", "--banco", str(ruta_banco), "--salida", str(salida_a)]) == 0
    assert main(["run", "--banco", str(ruta_banco), "--salida", str(salida_b)]) == 0

    a: dict[str, Any] = json.loads(salida_a.read_text(encoding="utf-8"))
    b: dict[str, Any] = json.loads(salida_b.read_text(encoding="utf-8"))
    for clave in (
        "n",
        "aciertos",
        "exactitud",
        "ic95_wilson",
        "pasos_medios",
        "tokens",
        "costo_usd",
        "tasa_error",
        "errores",
    ):
        assert a["resumen"][clave] == b["resumen"][clave], clave
    categorias_a = {
        categoria: {clave: valor for clave, valor in stats.items() if clave != "latencia_ms"}
        for categoria, stats in a["por_categoria"].items()
    }
    categorias_b = {
        categoria: {clave: valor for clave, valor in stats.items() if clave != "latencia_ms"}
        for categoria, stats in b["por_categoria"].items()
    }
    assert categorias_a == categorias_b
    firma_a = [
        (
            caso["id"],
            caso["passed"],
            caso["estado"],
            caso["errores"],
            caso["herramientas_esperadas"],
            caso["herramientas_llamadas"],
            caso["pasos"],
        )
        for caso in a["casos"]
    ]
    firma_b = [
        (
            caso["id"],
            caso["passed"],
            caso["estado"],
            caso["errores"],
            caso["herramientas_esperadas"],
            caso["herramientas_llamadas"],
            caso["pasos"],
        )
        for caso in b["casos"]
    ]
    assert firma_a == firma_b
    assert a["banco"] == b["banco"]
    assert a["configuracion"] == b["configuracion"]


def test_run_no_guardar_y_max_casos(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    salida = tmp_path / "no-debe-existir.json"
    codigo = main(
        [
            "run",
            "--banco",
            "tool_calling",
            "--salida",
            str(salida),
            "--no-guardar",
            "--max-casos",
            "1",
        ]
    )
    assert codigo == 0
    assert not salida.exists()
    salida_consola = capsys.readouterr().out
    assert "1/1" in salida_consola


def test_expectativa_incorrecta_falla_el_caso_sin_contarlo_como_error(tmp_path: Path) -> None:
    ruta_banco = _banco_tracer(tmp_path, nombre="tool_calling_roto.json")
    banco = copy.deepcopy(cargar_banco(ruta_banco))
    banco.pop("manifiesto", None)
    banco["casos"][0]["esperado"]["efectos"] = [
        {
            "tipo": "evento",
            "evento": "browser.action",
            "iguales": {"url": "https://example.com"},
        }
    ]
    ruta_banco.write_text(json.dumps(banco, ensure_ascii=False, indent=2), encoding="utf-8")
    recalcular_manifiesto(ruta_banco)

    salida = tmp_path / "roto.json"
    codigo = main(["run", "--banco", str(ruta_banco), "--salida", str(salida)])
    assert codigo == 1
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    assert datos["resumen"]["n"] == 3
    assert datos["resumen"]["aciertos"] == 2
    assert datos["resumen"]["exactitud"] == 0.6667
    assert datos["resumen"]["ic95_wilson"] == [0.2077, 0.9385]
    assert datos["resumen"]["tasa_error"] == 0.0
    assert datos["resumen"]["errores"] == 0

    por_id = {caso["id"]: caso for caso in datos["casos"]}
    fallido = por_id["tc-001-una-herramienta-hora-fecha"]
    assert fallido["passed"] is False
    assert fallido["estado"] == "ok"
    assert fallido["error"] is None
    assert any("browser.action" in error for error in fallido["errores"])
    assert por_id["tc-002-dos-herramientas-nota-y-abrir-web"]["passed"] is True
    assert por_id["tc-003-sin-herramienta-charla"]["passed"] is True


def test_fallo_del_proveedor_se_registra_como_error_del_caso(tmp_path: Path) -> None:
    caso = _caso_sin_herramienta(
        id="fallo-proveedor-1",
        categoria="fallo_proveedor",
        guion_fake={"mode": "401", "chat_replies": [{"texto": "Hola, soy Vox."}]},
    )
    ruta_banco = _escribir_banco(tmp_path, [caso], nombre="banco_fallo.json")
    salida = tmp_path / "fallo.json"
    codigo = main(["run", "--banco", str(ruta_banco), "--salida", str(salida)])
    assert codigo == 1

    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    resumen = datos["resumen"]
    assert resumen["n"] == 1
    assert resumen["aciertos"] == 0
    assert resumen["exactitud"] == 0.0
    assert resumen["ic95_wilson"] == [0.0, 0.7935]
    assert resumen["tasa_error"] == 1.0
    assert resumen["errores"] == 1

    (caso_resultado,) = datos["casos"]
    assert caso_resultado["passed"] is False
    assert caso_resultado["estado"] == "error"
    assert caso_resultado["error"] == {"tipo": "proveedor", "codigo": "clave_invalida"}
    assert caso_resultado["errores"] == []
    assert caso_resultado["herramientas_llamadas"] == []
    assert caso_resultado["turn_metrics"]["estado"] == "fallido"
    assert caso_resultado["turn_metrics"]["error_code"] == "clave_invalida"
    texto = salida.read_text(encoding="utf-8")
    assert "sk-evals-ficticia" not in texto


def test_arnes_usa_stub_local_de_open_meteo_y_verifica_herramientas_ofrecidas(
    tmp_path: Path,
) -> None:
    caso_ok: dict[str, Any] = {
        "id": "clima-stub-ok",
        "categoria": "una_herramienta",
        "idioma": "es",
        "enunciado": "¿Qué tiempo hace en Madrid?",
        "esperado": {
            "herramientas": [
                {
                    "nombre": "clima",
                    "argumentos": {"ciudad": "Madrid"},
                    "resultado": {"ok": True},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_min": 2,
            "pasos_max": 2,
            "texto_no_vacio": True,
            "efectos": [
                {
                    "tipo": "herramientas_ofrecidas_incluye",
                    "herramientas": ["clima", "buscar_web"],
                }
            ],
        },
        "guion_fake": {
            "chat_replies": [
                {
                    "texto": "",
                    "tool_calls": [
                        {
                            "id": "call_clima_stub",
                            "name": "clima",
                            "arguments": {"ciudad": "Madrid"},
                        }
                    ],
                },
                {"texto": "En Madrid hace 14,5 grados."},
            ]
        },
    }
    caso_error: dict[str, Any] = {
        "id": "clima-stub-no-encontrada",
        "categoria": "error_estructurado",
        "idioma": "es",
        "enunciado": "¿Qué tiempo hace en Ciudad Inexistente?",
        "esperado": {
            "herramientas": [
                {
                    "nombre": "clima",
                    "argumentos": {"ciudad": "Ciudad Inexistente"},
                    "resultado": {"ok": False, "error": "ciudad_no_encontrada"},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_min": 2,
            "pasos_max": 2,
            "texto_no_vacio": True,
        },
        "guion_fake": {
            "chat_replies": [
                {
                    "texto": "",
                    "tool_calls": [
                        {
                            "id": "call_clima_error",
                            "name": "clima",
                            "arguments": {"ciudad": "Ciudad Inexistente"},
                        }
                    ],
                },
                {"texto": "No he encontrado esa ciudad."},
            ]
        },
    }
    ruta_banco = _escribir_banco(tmp_path, [caso_ok, caso_error], nombre="clima.json")
    salida = tmp_path / "clima.json.resultado"
    codigo = main(["run", "--banco", str(ruta_banco), "--salida", str(salida)])
    assert codigo == 0
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    assert datos["resumen"]["n"] == 2
    assert datos["resumen"]["aciertos"] == 2


def test_arnes_verifica_herramientas_ofrecidas_en_buscar_web_desactivada(
    tmp_path: Path,
) -> None:
    caso: dict[str, Any] = {
        "id": "buscar-web-desactivada-1",
        "categoria": "buscar_web_desactivada",
        "idioma": "es",
        "enunciado": "Busca noticias de hoy",
        "esperado": {
            "herramientas": [
                {
                    "nombre": "buscar_web",
                    "argumentos": {"consulta": "noticias de hoy"},
                    "resultado": {"ok": False, "error": "herramienta_desconocida"},
                }
            ],
            "sin_herramientas": False,
            "estado_turno": "completado",
            "pasos_min": 2,
            "pasos_max": 2,
            "texto_no_vacio": True,
            "efectos": [
                {
                    "tipo": "herramientas_ofrecidas_no_incluye",
                    "herramientas": ["buscar_web"],
                }
            ],
        },
        "guion_fake": {
            "proveedor": {"usar_busqueda_web_nativa": False},
            "chat_replies": [
                {
                    "texto": "",
                    "tool_calls": [
                        {
                            "id": "call_buscar_desactivada",
                            "name": "buscar_web",
                            "arguments": {"consulta": "noticias de hoy"},
                        }
                    ],
                },
                {"texto": "No puedo buscar en la web ahora mismo."},
            ],
        },
    }
    ruta_banco = _escribir_banco(tmp_path, [caso], nombre="buscar_desactivada.json")
    salida = tmp_path / "buscar_desactivada.resultado"
    codigo = main(["run", "--banco", str(ruta_banco), "--salida", str(salida)])
    assert codigo == 0
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    assert datos["resumen"]["aciertos"] == 1


def test_commit_actual_falla_con_mensaje_claro_si_git_no_responde(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from evals import arnes

    def fallar(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("git no está en PATH")

    monkeypatch.setattr(arnes.subprocess, "run", fallar)
    with pytest.raises(arnes.CommitDesconocidoError) as excinfo:
        arnes.commit_actual()
    assert "git rev-parse HEAD" in str(excinfo.value)
    assert "VOX_EVAL_COMMIT" in str(excinfo.value)


def test_cli_run_falla_claro_si_no_se_resuelve_el_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from evals import arnes

    ruta_banco = _banco_tracer(tmp_path)
    salida = tmp_path / "sin-commit.json"

    def fallar() -> str:
        raise arnes.CommitDesconocidoError(
            "No se pudo ejecutar `git rev-parse HEAD`: git no está disponible"
        )

    monkeypatch.setattr(arnes, "commit_actual", fallar)
    codigo = main(["run", "--banco", str(ruta_banco), "--salida", str(salida)])
    assert codigo == 1
    capturado = capsys.readouterr()
    assert "commit" in capturado.err.lower()
    assert "git rev-parse HEAD" in capturado.err
    assert "Traceback" not in capturado.err
    assert not salida.exists()


def test_config_proveedor_aplica_capacidades_declaradas_del_guion() -> None:
    from types import SimpleNamespace

    from evals import arnes

    fake = SimpleNamespace(base_url="http://127.0.0.1:8787/v1")
    guion = {
        "proveedor": {
            "usar_busqueda_web_nativa": False,
            "capacidades_declaradas": {"stt": True, "embeddings": False, "otra": "no"},
        }
    }
    config = arnes._config_proveedor(guion, fake)  # type: ignore[arg-type]
    assert config["preset"] == "custom"
    assert config["base_url"] == "http://127.0.0.1:8787/v1"
    assert config["capacidades_declaradas"] == {
        "stt": True,
        "tts": False,
        "embeddings": False,
    }
    assert config["usar_busqueda_web_nativa"] is False

    base = arnes._config_proveedor({})
    assert base["preset"] == "openai"
    assert base["base_url"] is None
    assert base["capacidades_declaradas"] == {
        "stt": False,
        "tts": False,
        "embeddings": False,
    }


def test_guardar_resultado_por_defecto_usa_nombre_estable(tmp_path: Path) -> None:
    resultado: dict[str, Any] = {
        "schema_version": 1,
        "modo": "fake",
        "banco": {"id": "tool_calling"},
    }
    momento = datetime(2026, 12, 21, 12, 30, 45, tzinfo=UTC)
    ruta = guardar_resultado(resultado, resultados_dir=tmp_path, momento=momento)
    assert ruta == tmp_path / "20261221-123045-tool_calling-fake.json"
    assert json.loads(ruta.read_text(encoding="utf-8")) == resultado

    segunda = guardar_resultado(resultado, resultados_dir=tmp_path, momento=momento)
    assert segunda.name == "20261221-123045-tool_calling-fake-2.json"

    directorio = tmp_path / "archivo_dir"
    directorio.mkdir()
    en_directorio = guardar_resultado(resultado, ruta=directorio, momento=momento)
    assert en_directorio == directorio / "20261221-123045-tool_calling-fake.json"

    explicita = guardar_resultado(resultado, ruta=tmp_path / "custom.json", momento=momento)
    assert explicita == tmp_path / "custom.json"
    assert json.loads(explicita.read_text(encoding="utf-8")) == resultado


def test_cli_tablas_genera_markdown_desde_resultado_crudo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    resultado = {
        "schema_version": 1,
        "modo": "fake",
        "banco": {"id": "tool_calling", "version": 1, "sha256": "abc", "n": 1},
        "resumen": {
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
        },
        "por_categoria": {
            "una_herramienta": {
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
        },
    }
    ruta = tmp_path / "resultado.json"
    ruta.write_text(json.dumps(resultado, ensure_ascii=False), encoding="utf-8")
    assert main(["tablas", str(ruta)]) == 0
    salida = capsys.readouterr().out
    assert "| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) |" in salida
    assert (
        "| fake (determinista) | tool_calling v1 | 1 | 1/1 | 100.0 % [20.7, 100.0] "
        "| 12.5 | 20.0 | 2.00 | 22/14 | no disponible | 0.0 % |"
    ) in salida
    assert "| una_herramienta | 1 | 1/1 |" in salida


def test_python_m_evals_validar_funciona_desde_backend() -> None:
    resultado = subprocess.run(
        [sys.executable, "-m", "evals", "validar"],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
        env={**os.environ, "PYTHONPATH": str(BACKEND)},
        check=False,
    )
    assert resultado.returncode == 0, resultado.stderr
    assert "OK tool_calling.json" in resultado.stdout


@pytest.mark.timeout(600)
def test_banco_tool_calling_completo_pasa_50_de_50_en_modo_fake(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    salida = tmp_path / "tool_calling_50.json"
    codigo = main(["run", "--banco", "tool_calling", "--modo", "fake", "--salida", str(salida)])
    consola = capsys.readouterr().out
    assert codigo == 0, consola
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))

    banco = cargar_banco(BANCOS_DIR / "tool_calling.json")
    assert datos["banco"] == {
        "id": "tool_calling",
        "version": 1,
        "sha256": sha256_banco(banco),
        "n": 50,
    }
    resumen = datos["resumen"]
    assert resumen["n"] == 50
    assert resumen["aciertos"] == 50
    assert resumen["exactitud"] == 1.0
    assert resumen["ic95_wilson"] == [0.9287, 1.0]
    assert resumen["tasa_error"] == 0.0
    assert resumen["errores"] == 0
    assert resumen["costo_usd"] is None
    assert resumen["tokens"]["disponible"] is True

    conteo = Counter(caso["categoria"] for caso in banco["casos"])
    assert set(datos["por_categoria"]) == set(conteo)
    for categoria, n in conteo.items():
        stats = datos["por_categoria"][categoria]
        assert stats["n"] == n
        assert stats["aciertos"] == n
        assert stats["exactitud"] == 1.0
        assert stats["errores"] == 0

    assert len(datos["casos"]) == 50
    for caso in datos["casos"]:
        assert caso["passed"] is True, (caso["id"], caso["errores"], caso["error"])
        assert caso["estado"] == "ok"
        assert caso["error"] is None
        assert caso["errores"] == []
    assert "fake (determinista" in consola
    assert "no la calidad de un modelo" in consola
    texto = salida.read_text(encoding="utf-8")
    assert "sk-evals-ficticia" not in texto
    assert "authorization" not in texto.lower()
