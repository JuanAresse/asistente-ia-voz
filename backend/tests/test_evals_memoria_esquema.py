"""Pruebas del validador offline y del manifiesto del banco ``memoria``."""

from __future__ import annotations

import copy
from collections import Counter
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

MEMORIA = BANCOS_DIR / "memoria.json"
CATEGORIAS_ESPERADAS = {
    "guardar_explicito": 4,
    "guardar_automatico": 5,
    "actualizar_preferencia": 5,
    "contradecir": 4,
    "olvidar": 4,
    "aislar_perfiles": 4,
    "fallback_sin_embeddings": 4,
}


def _banco_memoria() -> dict[str, Any]:
    datos: dict[str, Any] = cargar_banco(MEMORIA)
    copia: dict[str, Any] = copy.deepcopy(datos)
    return copia


def _errores(banco: dict[str, Any]) -> list[str]:
    banco["manifiesto"] = manifiesto_de(banco)
    return validar_banco(banco, nombre="memoria.json")


def _caso(banco: dict[str, Any], id_caso: str) -> dict[str, Any]:
    for caso in banco["casos"]:
        if isinstance(caso, dict) and caso.get("id") == id_caso:
            encontrado: dict[str, Any] = caso
            return encontrado
    raise AssertionError(f"no existe el caso {id_caso}")


def _texto(errores: list[str]) -> str:
    return "\n".join(errores)


def test_banco_memoria_real_valida_tiene_30_casos_y_manifiesto_coherente() -> None:
    assert MEMORIA.exists()
    datos = cargar_banco(MEMORIA)

    assert validar_archivo(MEMORIA) == []
    manifiesto = datos["manifiesto"]
    assert manifiesto == manifiesto_de(datos)
    assert manifiesto["algoritmo"] == "sha256"
    assert manifiesto["sha256"] == sha256_banco(datos)
    assert len(manifiesto["sha256"]) == 64
    assert manifiesto["n_casos"] == 30
    assert len(datos["casos"]) == 30
    assert manifiesto["categorias"] == sorted(CATEGORIAS_ESPERADAS)
    conteos = Counter(caso["categoria"] for caso in datos["casos"])
    assert dict(conteos) == CATEGORIAS_ESPERADAS
    ids = [caso["id"] for caso in datos["casos"]]
    assert len(ids) == len(set(ids))
    for caso in datos["casos"]:
        assert 1 <= len(caso["pasos"]) <= 3


def test_validador_memoria_exige_30_casos_y_conteos_exactos_por_categoria() -> None:
    banco = _banco_memoria()
    banco["casos"].pop()
    errores = _errores(banco)
    texto = _texto(errores)
    assert "30 casos" in texto
    assert "categoría 'fallback_sin_embeddings'" in texto

    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["categoria"] = "categoria_fantasma"
    texto = _texto(_errores(banco))
    assert "categoría desconocida 'categoria_fantasma'" in texto
    assert "categoría 'guardar_explicito'" in texto


def test_validador_memoria_rechaza_id_duplicado() -> None:
    banco = _banco_memoria()
    _caso(banco, "mem-002-guardar-explicito-alergia")["id"] = "mem-001-guardar-explicito-nombre"
    assert "duplicado" in _texto(_errores(banco))


def test_validador_memoria_rechaza_pasos_vacios_o_mas_de_tres() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["pasos"] = []
    texto = _texto(_errores(banco))
    assert "pasos" in texto

    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["pasos"] = [copy.deepcopy(caso["pasos"][0]) for _ in range(4)]
    assert "entre 1 y 3" in _texto(_errores(banco))


def test_validador_memoria_rechaza_paso_sin_guion_ni_chat_replies() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-005-guardar-automatico-preferencia")
    del caso["pasos"][0]["guion_fake"]
    texto = _texto(_errores(banco))
    assert "guion_fake" in texto

    banco = _banco_memoria()
    caso = _caso(banco, "mem-005-guardar-automatico-preferencia")
    caso["pasos"][0]["guion_fake"]["chat_replies"] = []
    assert "chat_replies" in _texto(_errores(banco))


def test_validador_memoria_rechaza_expectativas_vacias_o_incompletas() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    del caso["esperado"]["prompt"]
    assert "prompt" in _texto(_errores(banco))

    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    del caso["esperado"]["recuerdos"]
    assert "recuerdos" in _texto(_errores(banco))

    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["esperado"]["metricas"] = []
    assert "metricas" in _texto(_errores(banco))


def test_validador_memoria_rechaza_operacion_de_extraccion_invalida() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-005-guardar-automatico-preferencia")
    caso["pasos"][0]["guion_fake"]["extraction_replies"] = [
        {"operaciones": [{"accion": "borrar", "contenido": "Algo"}]}
    ]
    assert "accion" in _texto(_errores(banco))

    banco = _banco_memoria()
    caso = _caso(banco, "mem-005-guardar-automatico-preferencia")
    caso["pasos"][0]["guion_fake"]["extraction_replies"] = [
        {"operaciones": [{"accion": "guardar"}]}
    ]
    assert "contenido" in _texto(_errores(banco))

    banco = _banco_memoria()
    caso = _caso(banco, "mem-010-actualizar-preferencia-ciudad")
    caso["pasos"][1]["guion_fake"]["extraction_replies"] = [
        {
            "operaciones": [
                {
                    "accion": "actualizar",
                    "id": "11111111-1111-4111-8111-111111111111",
                    "contenido": "Vive en Valencia",
                }
            ]
        }
    ]
    assert "id" in _texto(_errores(banco))


def test_validador_memoria_rechaza_herramienta_esperada_inconsistente_con_el_guion() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["esperado"]["turnos"][0]["herramientas"][0]["argumentos"]["contenido"] = (
        "El Usuario se llama Bea"
    )
    texto = _texto(_errores(banco))
    assert "no coinciden" in texto


def test_validador_memoria_rechaza_prompt_no_anclado_en_el_guion() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["esperado"]["prompt"][0]["contiene"] = ["El Usuario se llama Pepita"]
    texto = _texto(_errores(banco))
    assert "no aparece en el guion" in texto


def test_validador_memoria_rechaza_perfiles_incoherentes_en_aislamiento() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-023-aislar-perfiles-ciudades-distintas")
    caso["pasos"][1]["perfil"] = "A"
    texto = _texto(_errores(banco))
    assert "perfiles" in texto or "perfil" in texto


def test_validador_memoria_rechaza_cobertura_incompleta_de_categoria() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-027-fallback-fallo-embeddings")
    for metrica in caso["esperado"]["metricas"]:
        if metrica.get("turno") == 1:
            metrica["modo_recuperacion"] = "vectorial"
    texto = _texto(_errores(banco))
    assert "fallback_sin_embeddings" in texto

    banco = _banco_memoria()
    caso = _caso(banco, "mem-001-guardar-explicito-nombre")
    caso["pasos"][0]["guion_fake"]["chat_replies"] = [{"texto": "Hola."}]
    caso["esperado"]["turnos"][0]["herramientas"] = []
    texto = _texto(_errores(banco))
    assert "guardar_explicito" in texto


def test_validador_memoria_acepta_capacidades_declaradas_en_proveedor() -> None:
    banco = _banco_memoria()
    caso = _caso(banco, "mem-028-fallback-capacidad-ausente")
    caso["pasos"][0]["guion_fake"]["proveedor"]["capacidades_declaradas"]["embeddings"] = "no"
    assert "capacidades_declaradas" in _texto(_errores(banco))


def test_cli_validar_valida_tool_calling_y_memoria(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["validar"]) == 0
    salida = capsys.readouterr().out
    assert "OK tool_calling.json" in salida
    assert "OK memoria.json" in salida

    assert main(["manifest", "--banco", "memoria"]) == 0
    salida = capsys.readouterr().out
    assert "sha256=" in salida
    assert "n_casos=30" in salida
    datos = cargar_banco(MEMORIA)
    assert datos["manifiesto"]["sha256"] == sha256_banco(datos)
