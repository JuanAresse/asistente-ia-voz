"""Pruebas del arnés y la agregación de latencia y costo (banco ``latencia`` v1)."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from evals.arnes import DATABASE_URL_POR_DEFECTO
from evals.cli import main
from evals.esquema import BANCOS_DIR, cargar_banco, resumen_banco
from evals.estadistica import ic_wilson_redondeado
from evals.latencia import (
    CATEGORIAS_LATENCIA,
    ejecutar_banco_latencia,
    resumen_latencia_casos,
)

RUTA_BANCO = BANCOS_DIR / "latencia.json"
FECHA_FIJA = datetime(2026, 12, 22, 12, 0, 0, tzinfo=UTC)


def _caso_sintetico(
    *,
    estado: str = "completado",
    pasado: bool = True,
    stt: float | None = 10.0,
    contexto: float | None = 5.0,
    primer_delta: float | None = 4.0,
    tts: float | None = 3.0,
    primer_audio: float | None = 25.0,
    total: float | None = 40.0,
    entrada: int | None = 10,
    salida: int | None = 6,
    costo: float | None = None,
) -> dict[str, Any]:
    return {
        "id": f"caso-{estado}",
        "categoria": "sin_herramienta",
        "repeticion": 0,
        "passed": pasado,
        "estado": estado,
        "stt_ms": stt,
        "contexto_ms": contexto,
        "primer_delta_ms": primer_delta,
        "tts_ms": tts,
        "primer_audio_ms": primer_audio,
        "total_ms": total,
        "tokens": {
            "entrada": entrada,
            "salida": salida,
            "total": (entrada + salida if entrada is not None and salida is not None else None),
            "disponible": entrada is not None or salida is not None,
        },
        "costo_usd": costo,
    }


def test_resumen_latencia_casos_agrega_estados_etapas_tokens_y_tasa_de_error() -> None:
    casos = [
        _caso_sintetico(total=100.0, primer_audio=20.0),
        _caso_sintetico(total=200.0, primer_audio=40.0),
        _caso_sintetico(
            estado="interrumpido",
            total=300.0,
            primer_audio=60.0,
            salida=None,
        ),
        _caso_sintetico(
            estado="fallido",
            pasado=True,
            stt=30.0,
            contexto=15.0,
            primer_delta=None,
            tts=None,
            primer_audio=None,
            total=50.0,
            entrada=3,
            salida=None,
        ),
    ]
    resumen = resumen_latencia_casos(casos)
    assert resumen["n"] == 4
    assert resumen["intentos"] == 4
    assert resumen["aciertos"] == 4
    assert resumen["estados"] == {
        "completado": 2,
        "interrumpido": 1,
        "fallido": 1,
        "error": 0,
    }
    assert resumen["fallidos"] == 1
    assert resumen["interrupciones"] == 1
    assert resumen["errores"] == 0
    assert resumen["tasa_error"] == 0.25
    assert resumen["tasa_error_ic95_wilson"] == ic_wilson_redondeado(1, 4)

    primer_audio = resumen["primer_audio_ms"]
    assert primer_audio["n"] == 3
    assert primer_audio["p50"] == 40.0  # nearest-rank: rango 2 de [20, 40, 60]
    assert primer_audio["p95"] == 60.0
    assert primer_audio["media"] == 40.0

    etapas = resumen["etapas_ms"]
    assert etapas["stt_ms"]["n"] == 4
    assert etapas["stt_ms"]["p50"] == 10.0
    assert etapas["stt_ms"]["p95"] == 30.0
    assert etapas["total_ms"]["n"] == 4
    assert etapas["total_ms"]["p50"] == 100.0
    assert etapas["total_ms"]["p95"] == 300.0
    assert etapas["contexto_ms"]["n"] == 4
    assert etapas["primer_delta_ms"]["n"] == 3
    assert etapas["tts_ms"]["n"] == 3

    tokens = resumen["tokens"]
    assert tokens["disponible"] is True
    assert tokens["entrada"] == 33
    assert tokens["salida"] == 12
    assert tokens["total"] == 32

    assert resumen["costo_usd"] is None
    assert resumen["costo_medio_usd"] is None


def test_resumen_latencia_casos_calcula_costo_solo_si_todos_los_casos_lo_tienen() -> None:
    casos = [
        _caso_sintetico(costo=0.001),
        _caso_sintetico(costo=0.003),
    ]
    resumen = resumen_latencia_casos(casos)
    assert resumen["costo_usd"] == pytest.approx(0.004)
    assert resumen["costo_medio_usd"] == pytest.approx(0.002)

    parcial = [_caso_sintetico(costo=0.001), _caso_sintetico(costo=None)]
    assert resumen_latencia_casos(parcial)["costo_usd"] is None


def test_resumen_latencia_casos_sin_datos_no_falla() -> None:
    resumen = resumen_latencia_casos([])
    assert resumen["n"] == 0
    assert resumen["tasa_error"] == 0.0
    assert resumen["tasa_error_ic95_wilson"] == [0.0, 1.0]
    assert resumen["primer_audio_ms"] == {"n": 0, "p50": None, "p95": None, "media": None}
    assert resumen["etapas_ms"]["stt_ms"]["p50"] is None
    assert resumen["tokens"] == {
        "entrada": None,
        "salida": None,
        "total": None,
        "disponible": False,
    }
    assert resumen["costo_usd"] is None


def test_ejecutar_banco_latencia_completo_una_repeticion() -> None:
    banco = cargar_banco(RUTA_BANCO)
    url_base_datos = os.environ.get("DATABASE_URL") or DATABASE_URL_POR_DEFECTO
    partes_url = urlsplit(url_base_datos)
    resultado = ejecutar_banco_latencia(
        banco,
        modo="fake",
        repeticiones=1,
        ahora=FECHA_FIJA,
        commit="abc123def456",
    )

    assert resultado["schema_version"] == 1
    assert resultado["fecha"] == "2026-12-22T12:00:00+00:00"
    assert resultado["commit"] == "abc123def456"
    assert resultado["modo"] == "fake"
    assert resultado["proveedor"] == "fake"
    assert set(resultado["modelos"]) == {"chat", "stt", "tts", "embeddings"}
    assert resultado["banco"] == resumen_banco(banco)
    assert resultado["configuracion"] == {
        "semilla": 0,
        "repeticiones": 1,
        "max_casos": None,
        "presupuesto_max_usd": None,
        "calentamiento": 1,
    }
    condiciones = resultado["condiciones"]
    assert condiciones["entorno"] == "local"
    assert condiciones["base_datos"]["motor"] == "PostgreSQL con pgvector"
    assert condiciones["base_datos"]["host"] == partes_url.hostname
    assert condiciones["base_datos"]["puerto"] == partes_url.port
    assert condiciones["base_datos"]["base"] == partes_url.path.lstrip("/")
    assert "credenciales" not in condiciones["base_datos"]
    assert condiciones["sistema_operativo"]
    assert resultado["tabla_precios"] is None

    resumen = resultado["resumen"]
    assert resumen["n"] == 6
    assert resumen["intentos"] == 6
    assert resumen["aciertos"] == 6
    assert resumen["estados"] == {
        "completado": 4,
        "interrumpido": 1,
        "fallido": 1,
        "error": 0,
    }
    assert resumen["fallidos"] == 1
    assert resumen["interrupciones"] == 1
    assert resumen["errores"] == 0
    assert resumen["tasa_error"] == round(1 / 6, 4)
    assert resumen["tasa_error_ic95_wilson"] == ic_wilson_redondeado(1, 6)
    assert resumen["costo_usd"] is None
    assert resumen["tokens"]["disponible"] is True
    assert resumen["tokens"]["entrada"] > 0
    assert resumen["tokens"]["salida"] > 0
    assert resumen["tokens"]["total"] == resumen["tokens"]["entrada"] + resumen["tokens"]["salida"]

    assert resumen["primer_audio_ms"]["n"] == 5
    assert resumen["primer_audio_ms"]["p50"] > 0
    assert resumen["primer_audio_ms"]["p95"] >= resumen["primer_audio_ms"]["p50"]
    etapas = resumen["etapas_ms"]
    assert etapas["stt_ms"]["n"] == 6
    assert etapas["contexto_ms"]["n"] == 6
    assert etapas["total_ms"]["n"] == 6
    assert etapas["primer_delta_ms"]["n"] == 5
    assert etapas["tts_ms"]["n"] == 5
    for nombre in ("stt_ms", "contexto_ms", "primer_delta_ms", "tts_ms", "total_ms"):
        assert etapas[nombre]["p50"] > 0, nombre

    assert set(resultado["por_escenario"]) == set(CATEGORIAS_LATENCIA)
    for categoria, stats in resultado["por_escenario"].items():
        assert stats["n"] == 1, categoria
        assert stats["aciertos"] == 1, categoria

    casos = {caso["categoria"]: caso for caso in resultado["casos"]}
    assert len(resultado["casos"]) == 6
    for caso in resultado["casos"]:
        assert caso["repeticion"] == 0
        assert caso["passed"] is True, caso["id"]
        assert caso["errores"] == [], caso["id"]
        assert isinstance(caso["latencia_ms"], float) and caso["latencia_ms"] > 0
        assert isinstance(caso["turn_metrics"], dict)
        assert caso["turn_metrics"]["estado"] == caso["estado"]

    sin_herramienta = casos["sin_herramienta"]
    assert sin_herramienta["estado"] == "completado"
    assert sin_herramienta["herramientas_llamadas"] == []
    assert sin_herramienta["frases_tts"] == 1
    assert sin_herramienta["primer_audio_ms"] > 0
    assert sin_herramienta["tts_ms"] > 0

    una = casos["una_herramienta"]
    assert una["estado"] == "completado"
    assert una["herramientas_llamadas"] == ["hora_fecha"]
    assert una["turn_metrics"]["pasos_herramientas"] == 2
    assert una["frases_tts"] == 1

    varias = casos["varias_frases_tts"]
    assert varias["estado"] == "completado"
    assert varias["frases_tts"] == 3
    assert varias["total_ms"] > 0

    interrumpido = casos["interrumpido"]
    assert interrumpido["estado"] == "interrumpido"
    assert interrumpido["passed"] is True
    assert interrumpido["interrumpido"] is True
    assert interrumpido["cancel_enviado"] is True
    assert interrumpido["primer_audio_ms"] > 0
    assert interrumpido["frases_tts"] >= 1

    fallido = casos["fallido"]
    assert fallido["estado"] == "fallido"
    assert fallido["passed"] is True
    assert fallido["error"] == {"tipo": "proveedor", "codigo": "proveedor_no_disponible"}
    assert fallido["error_code"] == "proveedor_no_disponible"
    assert fallido["stt_ms"] > 0
    assert fallido["contexto_ms"] > 0
    assert fallido["primer_audio_ms"] is None
    assert fallido["tts_ms"] is None
    assert fallido["primer_delta_ms"] is None
    assert fallido["total_ms"] > 0
    assert fallido["frases_tts"] == 0

    memoria = casos["memoria_con_inyeccion"]
    assert memoria["estado"] == "completado"
    assert memoria["recuerdos_inyectados"] >= 1
    assert memoria["modo_recuperacion"] == "vectorial"
    assert memoria["contexto_ms"] > 0

    crudo = json.dumps(resultado, ensure_ascii=False)
    assert "sk-evals-ficticia" not in crudo
    assert "Vives en Rosario" not in crudo
    assert "El Usuario vive en Rosario" not in crudo
    assert "authorization" not in crudo.lower()


def test_cli_run_latencia_fake_con_max_casos_y_semilla(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    salida = tmp_path / "latencia.json"
    codigo = main(
        [
            "run",
            "--banco",
            "latencia",
            "--modo",
            "fake",
            "--repeticiones",
            "1",
            "--max-casos",
            "2",
            "--semilla",
            "3",
            "--salida",
            str(salida),
        ]
    )
    assert codigo == 0
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    assert datos["banco"]["id"] == "latencia"
    assert datos["banco"]["n"] == 6
    assert datos["configuracion"]["semilla"] == 3
    assert datos["configuracion"]["repeticiones"] == 1
    assert datos["configuracion"]["max_casos"] == 2
    assert datos["resumen"]["n"] == 2
    assert set(datos["por_escenario"]) == {"sin_herramienta", "una_herramienta"}
    assert len(datos["casos"]) == 2

    stdout = capsys.readouterr().out
    assert "Banco: latencia v1" in stdout
    assert "Modo: fake (determinista" in stdout
    assert "Estados:" in stdout
    assert "Primer audio ms p50=" in stdout
    assert "Tasa de error:" in stdout


def test_cli_run_latencia_no_guardar_no_escribe_archivo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import evals.resultados as resultados

    monkeypatch.setattr(resultados, "RESULTADOS_DIR", tmp_path)
    import evals.cli as cli

    monkeypatch.setattr(cli, "RESULTADOS_DIR", tmp_path)
    codigo = main(
        [
            "run",
            "--banco",
            "latencia",
            "--modo",
            "fake",
            "--repeticiones",
            "1",
            "--max-casos",
            "1",
            "--no-guardar",
        ]
    )
    assert codigo == 0
    assert list(tmp_path.glob("*.json")) == []
    assert "Resultado guardado" not in capsys.readouterr().out


def test_cli_run_latencia_opencode_console_pendiente_sin_tocar_db_y_codigo_1(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://invalido:invalido@127.0.0.1:1/x")
    codigo = main(["run", "--banco", "latencia", "--modo", "opencode-console"])
    assert codigo == 1
    capturado = capsys.readouterr()
    assert "modo opencode-console (audio real con OpenCode Console) pendiente de créditos" in (
        capturado.err
    )
    assert "no implementado en Fase B (ticket 14)" in capturado.err
    assert "Traceback" not in capturado.err
    assert "Resultado guardado" not in capturado.out


def test_cli_run_latencia_rechaza_modo_no_soportado(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["run", "--banco", "latencia", "--modo", "modo-inexistente"])
    assert "--modo" in capsys.readouterr().err
