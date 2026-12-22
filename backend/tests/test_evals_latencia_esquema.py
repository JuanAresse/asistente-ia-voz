"""Validación offline y composición del banco ``latencia`` v1."""

from __future__ import annotations

import copy
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from evals.cli import main
from evals.esquema import (
    BANCOS_DIR,
    cargar_banco,
    manifiesto_de,
    sha256_banco,
    validar_archivo,
    validar_banco,
)
from evals.latencia import CATEGORIAS_LATENCIA

RUTA_BANCO = BANCOS_DIR / "latencia.json"


def _banco() -> dict[str, Any]:
    return cargar_banco(RUTA_BANCO)


def _sin_manifiesto(banco: dict[str, Any]) -> dict[str, Any]:
    return {clave: valor for clave, valor in banco.items() if clave != "manifiesto"}


def _errores(banco: dict[str, Any]) -> list[str]:
    datos = _sin_manifiesto(banco)
    datos["manifiesto"] = manifiesto_de(datos)
    return validar_banco(datos, nombre="latencia.json")


def test_banco_latencia_tiene_los_escenarios_fijos_y_manifiesto_valido() -> None:
    assert validar_archivo(RUTA_BANCO) == []
    banco = _banco()
    assert banco["schema_version"] == 1
    assert banco["banco"] == "latencia"
    assert banco["version"] == 1
    assert "MIT" in banco["descripcion"]
    casos = banco["casos"]
    assert len(casos) == 6
    assert len({caso["id"] for caso in casos}) == 6
    assert Counter(caso["categoria"] for caso in casos) == {
        categoria: 1 for categoria in CATEGORIAS_LATENCIA
    }
    assert banco["manifiesto"] == manifiesto_de(banco)
    assert banco["manifiesto"]["n_casos"] == 6
    assert banco["manifiesto"]["sha256"] == sha256_banco(banco)
    assert banco["manifiesto"]["categorias"] == sorted(CATEGORIAS_LATENCIA)


def test_banco_latencia_cubre_las_situaciones_pedidas() -> None:
    casos = {caso["categoria"]: caso for caso in _banco()["casos"]}

    sin_herramienta = casos["sin_herramienta"]
    assert sin_herramienta["esperado"]["estado_turno"] == "completado"
    assert sin_herramienta["esperado"]["herramientas"] == []

    una = casos["una_herramienta"]
    assert una["esperado"]["estado_turno"] == "completado"
    assert una["esperado"]["herramientas"] == ["hora_fecha"]

    varias = casos["varias_frases_tts"]
    assert varias["esperado"]["estado_turno"] == "completado"
    assert varias["esperado"]["frases_tts"] >= 3
    assert varias["guion_fake"]["chat_replies"][0]["texto"].count(".") >= 3

    interrumpido = casos["interrumpido"]
    assert interrumpido["esperado"]["estado_turno"] == "interrumpido"
    assert interrumpido["esperado"]["cancelar_tras"] == "primer_audio"
    guion_interrumpido = interrumpido["guion_fake"]["chat_replies"][0]
    assert guion_interrumpido["retraso"] > 0
    assert len(guion_interrumpido["piezas"]) >= 2

    fallido = casos["fallido"]
    assert fallido["esperado"]["estado_turno"] == "fallido"
    assert fallido["esperado"]["codigo_error_turno"] == "proveedor_no_disponible"
    assert "500" in fallido["guion_fake"]["mode_por_ruta"].values()

    memoria = casos["memoria_con_inyeccion"]
    assert memoria["esperado"]["estado_turno"] == "completado"
    assert memoria["esperado"]["recuerdos_inyectados_min"] == 1
    precarga = memoria["precarga"]["guion_fake"]["chat_replies"]
    llamadas = [call for reply in precarga for call in reply.get("tool_calls", [])]
    assert any(
        call["name"] == "recuerdo" and call["arguments"]["accion"] == "guardar"
        for call in llamadas
    )


def test_banco_latencia_no_contiene_claves_ni_credenciales() -> None:
    texto = RUTA_BANCO.read_text(encoding="utf-8")
    assert "sk-" not in texto
    assert "Bearer " not in texto
    assert "authorization" not in texto.lower()


@pytest.mark.parametrize(
    ("mutacion", "esperado"),
    [
        (
            lambda b: b["casos"].pop(),
            "6 escenarios",
        ),
        (
            lambda b: b["casos"][1]["esperado"].update({"herramientas": ["clima"]}),
            "guion_fake",
        ),
        (
            lambda b: b["casos"][3]["guion_fake"]["chat_replies"][0].update(
                {"retraso": 0, "piezas": ["Solo una."]}
            ),
            "interrumpido",
        ),
        (
            lambda b: b["casos"][3]["esperado"].pop("cancelar_tras"),
            "cancelar_tras",
        ),
        (
            lambda b: b["casos"][4]["guion_fake"].pop("mode_por_ruta"),
            "fallido",
        ),
        (
            lambda b: b["casos"][4]["esperado"].pop("codigo_error_turno"),
            "codigo_error_turno",
        ),
        (
            lambda b: b["casos"][2]["esperado"].update({"frases_tts": 1}),
            "frases_tts",
        ),
        (
            lambda b: b["casos"][5].pop("precarga"),
            "precarga",
        ),
        (
            lambda b: b["casos"][5]["esperado"].update({"recuerdos_inyectados_min": 0}),
            "recuerdos_inyectados_min",
        ),
        (
            lambda b: b["casos"][5]["precarga"]["guion_fake"]["chat_replies"][0][
                "tool_calls"
            ].clear(),
            "recuerdo",
        ),
        (
            lambda b: b["casos"][1]["guion_fake"].update({"mode_por_ruta": {"x": "500"}}),
            "fallido",
        ),
    ],
)
def test_validador_latencia_rechaza_bancos_inconsistentes(
    mutacion: Any, esperado: str
) -> None:
    banco = copy.deepcopy(_sin_manifiesto(_banco()))
    mutacion(banco)
    errores = _errores(banco)
    assert errores, "el banco mutado debía ser inválido"
    assert any(esperado.lower() in error.lower() for error in errores), errores


def test_cli_validar_incluye_latencia(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validar", "--banco", "latencia"]) == 0
    salida = capsys.readouterr().out
    assert "latencia.json: banco=latencia version=1 n=6" in salida
    assert main(["validar"]) == 0
    assert "latencia.json" in capsys.readouterr().out


def test_banco_latencia_manifiesto_se_puede_recalcular(tmp_path: Path) -> None:
    destino = tmp_path / "latencia.json"
    datos = _sin_manifiesto(_banco())
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assert main(["manifest", "--banco", str(destino)]) == 0
    assert validar_archivo(destino) == []
