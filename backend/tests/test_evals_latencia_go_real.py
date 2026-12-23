"""Pruebas de contrato sin red del modo ``opencode-go`` del banco ``latencia``."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from evals import go_real
from evals.cli import main
from evals.esquema import BANCOS_DIR, cargar_banco
from evals.estadistica import ic_wilson_redondeado
from evals.latencia import (
    CATEGORIAS_LATENCIA,
    CRITERIO_LATENCIA_REAL,
    ejecutar_banco_latencia,
)
from evals.tablas import tablas_markdown
from tests.upstream_go_simulado import UpstreamGoSimulado

RUTA_BANCO = BANCOS_DIR / "latencia.json"
FECHA_FIJA = datetime(2026, 12, 23, 12, 0, 0, tzinfo=UTC)
CLAVE_GO_FALSA = "sk-go-fake-latencia"
CLAVE_PUENTE_FALSA = "sk-puente-fake"


@contextmanager
def _upstream() -> Iterator[UpstreamGoSimulado]:
    up = UpstreamGoSimulado()
    try:
        yield up
    finally:
        up.close()


def _sin_secretos(texto: str) -> None:
    assert CLAVE_GO_FALSA not in texto
    assert CLAVE_PUENTE_FALSA not in texto
    assert "authorization" not in texto.lower()
    assert "bearer" not in texto.lower()


def _guiones_latencia_completos() -> list[dict[str, Any]]:
    return [
        {"texto": "Hola, soy Vox."},  # calentamiento
        {"texto": "Hola. Soy Vox. ¿Qué tal?"},  # sin_herramienta (3 frases)
        {
            "tool_calls": [
                {
                    "id": "call_hora_lat",
                    "name": "hora_fecha",
                    "arguments": {},
                }
            ]
        },  # una_herramienta, paso 1
        {"texto": "Son las diez y media."},  # una_herramienta, paso 2
        {"texto": "Soy Vox. Hablo poco. Y escucho mucho."},  # varias_frases_tts
        {
            "fragmentos": [
                "Primera frase del cuento. ",
                "Segunda frase del cuento. ",
                "Tercera frase del cuento.",
            ],
            "retraso": 0.15,
        },  # interrumpido
        {"texto": "Lo recordaré."},  # memoria_con_inyeccion: precarga
        {"texto": "Vives en Rosario."},  # memoria_con_inyeccion: Turno medido
    ]


def test_ejecutar_banco_latencia_opencode_go_contra_upstream_simulado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    banco = cargar_banco(RUTA_BANCO)
    monkeypatch.setenv("OPENCODE_API_KEY", CLAVE_GO_FALSA)
    monkeypatch.delenv("OPENCODE_ENV_LOCAL", raising=False)
    with _upstream() as up:
        up.chat_stream_guiones = _guiones_latencia_completos()
        up.chat_json_texto = json.dumps(
            {
                "operaciones": [
                    {
                        "accion": "guardar",
                        "contenido": "El Usuario vive en Rosario",
                        "id": None,
                        "contenido_anterior": None,
                        "critico": False,
                    }
                ]
            },
            ensure_ascii=False,
        )
        monkeypatch.setenv("OPENCODE_GO_BASE_URL", up.base_url)
        resultado = ejecutar_banco_latencia(
            banco,
            modo="opencode-go",
            repeticiones=1,
            ahora=FECHA_FIJA,
            commit="abc123def456",
            presupuesto_max_usd=0.5,
        )

    assert resultado["schema_version"] == 1
    assert resultado["fecha"] == "2026-12-23T12:00:00+00:00"
    assert resultado["commit"] == "abc123def456"
    assert resultado["modo"] == "opencode-go"
    assert resultado["proveedor"] == "opencode-go"
    assert resultado["modelos"] == {
        "chat": "deepseek-v4.1-flash",
        "stt": "fake-determinista",
        "tts": "fake-determinista",
        "embeddings": "text-embedding-3-small",
    }
    assert resultado["banco"]["id"] == "latencia"
    assert resultado["banco"]["n"] == 6
    configuracion = resultado["configuracion"]
    assert configuracion["semilla"] == 0
    assert configuracion["repeticiones"] == 1
    assert configuracion["max_casos"] is None
    assert configuracion["presupuesto_max_usd"] == 0.5
    assert configuracion["calentamiento"] == 1
    assert configuracion["audio"] == "fake-determinista"
    assert configuracion["tope_salida_tokens"] == go_real.TOPE_SALIDA_TOKENS_POR_DEFECTO
    assert configuracion["upstream_base_url"] == up.base_url

    condiciones = resultado["condiciones"]
    assert condiciones["entorno"] == "local"
    assert condiciones["sistema_operativo"]
    assert condiciones["base_datos"]["motor"] == "PostgreSQL con pgvector"
    assert "red" in condiciones
    assert condiciones["red"]["proveedor"] == "OpenCode Go"
    assert condiciones["red"]["upstream_base_url"] == up.base_url
    assert "OpenCode Go" in condiciones["nota_tiempos"]

    tabla_precios = resultado["tabla_precios"]
    assert tabla_precios["fecha"] == "2026-12-21"
    assert tabla_precios["fuente"]
    assert tabla_precios["modelo_chat"] == "deepseek-v4.1-flash"
    assert "usage.opencode.list_cost" in tabla_precios["base_calculo"]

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
    assert resumen["primer_audio_ms"]["n"] == 5
    assert resumen["primer_audio_ms"]["p50"] > 0
    assert resumen["primer_audio_ms"]["p95"] >= resumen["primer_audio_ms"]["p50"]
    assert resumen["etapas_ms"]["stt_ms"]["n"] == 6
    assert resumen["etapas_ms"]["contexto_ms"]["n"] == 6
    assert resumen["etapas_ms"]["total_ms"]["n"] == 6
    assert resumen["etapas_ms"]["primer_delta_ms"]["n"] == 5
    assert resumen["etapas_ms"]["tts_ms"]["n"] == 5
    assert resumen["tokens"]["disponible"] is True
    assert resumen["tokens"]["entrada"] > 0
    assert resumen["tokens"]["salida"] > 0
    assert isinstance(resumen["costo_usd"], float) and resumen["costo_usd"] > 0
    assert resumen["costo_medio_usd"] == round(resumen["costo_usd"] / 6, 8)
    assert resumen["aciertos_literal"] == 5
    assert resumen["aciertos_literal"] < resumen["aciertos"]

    assert resultado["grader_real"]["criterio"] == CRITERIO_LATENCIA_REAL
    assert resultado["grader_real"]["aciertos"] == 6
    assert resultado["grader_real"]["aciertos_literal"] == 5
    assert resultado["grader_real"]["n"] == 6

    assert set(resultado["por_escenario"]) == set(CATEGORIAS_LATENCIA)
    for categoria, stats in resultado["por_escenario"].items():
        assert stats["n"] == 1, categoria
        assert stats["aciertos"] == 1, categoria
        assert stats["costo_usd"] >= 0, categoria

    casos = {caso["categoria"]: caso for caso in resultado["casos"]}
    assert len(resultado["casos"]) == 6
    for caso in resultado["casos"]:
        assert caso["repeticion"] == 0
        assert caso["passed"] is True, caso["id"]
        assert caso["errores"] == [], caso["id"]
        assert caso["criterio_grader"] == CRITERIO_LATENCIA_REAL
        assert caso["turn_metrics"]["estado"] == caso["estado"]
        assert isinstance(caso["costo_usd"], float)

    sin_herramienta = casos["sin_herramienta"]
    assert sin_herramienta["estado"] == "completado"
    assert sin_herramienta["herramientas_llamadas"] == []
    assert sin_herramienta["frases_tts"] == 3
    assert sin_herramienta["grader_literal"]["passed"] is False
    assert any("frases TTS" in error for error in sin_herramienta["grader_literal"]["errores"])
    assert sin_herramienta["primer_audio_ms"] > 0

    una = casos["una_herramienta"]
    assert una["estado"] == "completado"
    assert una["herramientas_llamadas"] == ["hora_fecha"]
    assert una["frases_tts"] == 1

    varias = casos["varias_frases_tts"]
    assert varias["estado"] == "completado"
    assert varias["frases_tts"] == 3

    interrumpido = casos["interrumpido"]
    assert interrumpido["estado"] == "interrumpido"
    assert interrumpido["interrumpido"] is True
    assert interrumpido["cancel_enviado"] is True
    assert interrumpido["primer_audio_ms"] > 0
    assert interrumpido["frases_tts"] >= 1

    fallido = casos["fallido"]
    assert fallido["estado"] == "fallido"
    assert fallido["error"] == {"tipo": "proveedor", "codigo": "proveedor_no_disponible"}
    assert fallido["error_code"] == "proveedor_no_disponible"
    assert fallido["herramientas_llamadas"] == []
    assert fallido["primer_audio_ms"] is None
    assert fallido["frases_tts"] == 0

    memoria = casos["memoria_con_inyeccion"]
    assert memoria["estado"] == "completado"
    assert memoria["recuerdos_inyectados"] >= 1
    assert memoria["modo_recuperacion"] == "vectorial"

    uso = resultado["uso_proveedor"]
    totales = uso["totales"]
    assert totales["llamadas"] > 0
    assert totales["llamadas_upstream"] > 0
    assert totales["llamadas_locales"] > 0
    assert totales["tokens"]["disponible"] is True
    assert totales["list_cost_usd"] == pytest.approx(totales["costo_usd"])
    assert totales["list_cost_usd"] > 0
    assert totales["billing_source"] == "go-plus"
    assert totales["presupuesto_max_usd"] == 0.5
    # El resumen suma los Turnos medidos; uso_proveedor incluye además calentamiento y precarga.
    assert totales["costo_usd"] > resumen["costo_usd"] > 0
    assert "deepseek-v4.1-flash" in uso["por_modelo"]
    assert "text-embedding-3-small" in uso["por_modelo"]
    assert "fake-determinista" in uso["por_modelo"]
    assert {"stt", "tts", "embeddings", "chat", "extraccion"} <= set(uso["por_operacion"])
    upstream = [llamada for llamada in uso["por_llamada"] if llamada["upstream"] is True]
    assert upstream
    for llamada in upstream:
        assert llamada["usage_opencode"] is not None
        assert llamada["usage_opencode"]["billing_source"] == "go-plus"
        assert llamada["usage_opencode"]["list_cost"] is not None
        assert llamada["list_cost_usd"] == llamada["usage_opencode"]["list_cost"]
        assert llamada["costo_usd"] == llamada["list_cost_usd"]
    inyectadas = [
        llamada for llamada in uso["por_llamada"] if llamada.get("fallo_inyectado") == "chat_mode"
    ]
    assert len(inyectadas) == 1
    assert inyectadas[0]["upstream"] is False
    assert inyectadas[0]["status"] == 500
    assert inyectadas[0]["costo_usd"] == 0.0
    assert inyectadas[0]["operacion"] == "chat"
    assert len(up.requests) == totales["llamadas_upstream"]

    crudo = json.dumps(resultado, ensure_ascii=False)
    _sin_secretos(crudo)
    assert "Vives en Rosario" not in crudo
    assert "El Usuario vive en Rosario" not in crudo
    assert "Primera frase del cuento" not in crudo

    tabla = tablas_markdown(resultado)
    assert "opencode-go (real: chat+embeddings; audio falso)" in tabla
    assert "LLM/embeddings reales; audio simulado" in tabla
    linea_resumen = tabla.splitlines()[2]
    assert "no disponible" not in linea_resumen
    assert "| 0.000" in linea_resumen


def test_cli_run_latencia_opencode_go_y_tablas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    salida = tmp_path / "latencia-go.json"
    monkeypatch.setenv("OPENCODE_API_KEY", CLAVE_GO_FALSA)
    monkeypatch.delenv("OPENCODE_ENV_LOCAL", raising=False)
    with _upstream() as up:
        up.chat_stream_guiones = [
            {"texto": "Hola, soy Vox."},
            {"texto": "Hola. Soy Vox. ¿Qué tal?"},
        ]
        monkeypatch.setenv("OPENCODE_GO_BASE_URL", up.base_url)
        codigo = main(
            [
                "run",
                "--banco",
                "latencia",
                "--modo",
                "opencode-go",
                "--repeticiones",
                "1",
                "--max-casos",
                "1",
                "--presupuesto-max-usd",
                "0.5",
                "--salida",
                str(salida),
            ]
        )
        consola = capsys.readouterr()
        assert codigo == 0, consola.out + consola.err
        assert "Modo: opencode-go (real:" in consola.out
        assert "Uso proveedor:" in consola.out
        assert "list_cost_usd=" in consola.out
        assert "Costo USD:" in consola.out
        texto = salida.read_text(encoding="utf-8")
        _sin_secretos(texto + consola.out + consola.err)
        datos: dict[str, Any] = json.loads(texto)
        assert datos["modo"] == "opencode-go"
        assert datos["configuracion"]["max_casos"] == 1
        assert datos["configuracion"]["presupuesto_max_usd"] == 0.5
        assert datos["resumen"]["n"] == 1
        assert datos["resumen"]["aciertos"] == 1
        caso = datos["casos"][0]
        assert caso["categoria"] == "sin_herramienta"
        assert caso["passed"] is True
        assert caso["grader_literal"]["passed"] is False
        assert datos["resumen"]["costo_usd"] > 0
        assert "uso_proveedor" in datos

        assert main(["tablas", str(salida)]) == 0
        tablas = capsys.readouterr().out
        assert "opencode-go (real: chat+embeddings; audio falso)" in tablas
        assert "LLM/embeddings reales; audio simulado" in tablas
        assert "latencia v1" in tablas
        assert "no disponible" not in tablas.splitlines()[2]


def test_cli_run_latencia_opencode_go_presupuesto_aborta_sin_guardar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    salida = tmp_path / "latencia-abortada.json"
    monkeypatch.setenv("OPENCODE_API_KEY", CLAVE_GO_FALSA)
    monkeypatch.delenv("OPENCODE_ENV_LOCAL", raising=False)
    with _upstream() as up:
        monkeypatch.setenv("OPENCODE_GO_BASE_URL", up.base_url)
        codigo = main(
            [
                "run",
                "--banco",
                "latencia",
                "--modo",
                "opencode-go",
                "--repeticiones",
                "1",
                "--max-casos",
                "1",
                "--presupuesto-max-usd",
                "0.0000001",
                "--salida",
                str(salida),
            ]
        )
        capturado = capsys.readouterr()
        assert codigo == 1
        assert not salida.exists()
        assert "presupuesto" in capturado.err.lower()
        _sin_secretos(capturado.out + capturado.err)
        # El embedding sin precio verificado ahora reserva con tarifa conservadora
        # (mayor que 1e-7) y se bloquea localmente antes de llamar al upstream.
        assert up.requests == []
