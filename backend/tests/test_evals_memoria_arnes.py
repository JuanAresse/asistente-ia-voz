"""Pruebas de punta a punta del arnés del banco ``memoria`` (CLI → backend real)."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from evals.cli import main
from evals.esquema import BANCOS_DIR, cargar_banco, recalcular_manifiesto, sha256_banco

MEMORIA = BANCOS_DIR / "memoria.json"


def _banco_con_casos_primero(
    tmp_path: Path,
    ids: list[str],
    *,
    mutar: Callable[[dict[str, Any]], None] | None = None,
    nombre: str = "memoria_tmp.json",
) -> Path:
    banco = copy.deepcopy(cargar_banco(MEMORIA))
    casos = banco["casos"]
    por_id = {caso["id"]: caso for caso in casos}
    seleccionados = [por_id[id_caso] for id_caso in ids]
    resto = [caso for caso in casos if caso["id"] not in ids]
    banco["casos"] = [*seleccionados, *resto]
    if mutar is not None:
        mutar(seleccionados[0])
    ruta = tmp_path / nombre
    ruta.write_text(json.dumps(banco, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    recalcular_manifiesto(ruta)
    return ruta


def test_cli_run_memoria_escenarios_clave_pasan_en_modo_fake(tmp_path: Path) -> None:
    ids = [
        "mem-001-guardar-explicito-nombre",
        "mem-015-contradecir-ciudad-rosario-cordoba",
        "mem-025-aislar-perfiles-contenido-identico",
        "mem-030-fallback-presupuesto-tokens",
    ]
    ruta_banco = _banco_con_casos_primero(tmp_path, ids)
    salida = tmp_path / "memoria.json"

    codigo = main(
        [
            "run",
            "--banco",
            str(ruta_banco),
            "--modo",
            "fake",
            "--max-casos",
            "4",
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
    assert set(datos["modelos"]) == {"chat", "stt", "tts", "embeddings"}
    assert datos["banco"] == {
        "id": "memoria",
        "version": 1,
        "sha256": sha256_banco(cargar_banco(ruta_banco)),
        "n": 30,
    }
    assert datos["configuracion"] == {
        "semilla": 7,
        "repeticiones": 1,
        "max_casos": 4,
        "presupuesto_max_usd": None,
    }
    resumen = datos["resumen"]
    assert resumen["n"] == 4
    assert resumen["aciertos"] == 4
    assert resumen["exactitud"] == 1.0
    assert resumen["tasa_error"] == 0.0
    assert resumen["errores"] == 0
    assert isinstance(resumen["ic95_wilson"], list) and len(resumen["ic95_wilson"]) == 2
    assert set(resumen["latencia_inyeccion_ms"]) == {"p50", "p95"}
    assert datos["latencia_inyeccion_ms"] == resumen["latencia_inyeccion_ms"]
    assert datos["contaminacion_perfiles"] == 0
    assert datos["duplicados_residuales"] == 0
    assert set(datos["por_categoria"]) == {
        "guardar_explicito",
        "contradecir",
        "aislar_perfiles",
        "fallback_sin_embeddings",
    }
    for estadisticas in datos["por_categoria"].values():
        assert estadisticas["n"] == 1
        assert estadisticas["aciertos"] == 1
        assert "latencia_inyeccion_ms" in estadisticas
        assert "tasa_error" in estadisticas

    por_id = {caso["id"]: caso for caso in datos["casos"]}
    assert len(por_id) == 4
    for caso in datos["casos"]:
        assert caso["passed"] is True
        assert caso["estado"] == "ok"
        assert caso["error"] is None
        assert caso["errores"] == []
        assert caso["contaminacion_perfiles"] == 0
        assert caso["duplicados_residuales"] == 0
        assert caso["perfiles"]["A"]
        assert "latencia_inyeccion_ms" not in caso

    nombre = por_id["mem-001-guardar-explicito-nombre"]
    assert nombre["recuerdos_finales"]["A"] == [
        {
            "id": nombre["recuerdos_finales"]["A"][0]["id"],
            "contenido": "El Usuario se llama Ana",
            "critico": True,
        }
    ]
    assert nombre["pasos"][1]["prompt_recuerdos"] == ["El Usuario se llama Ana"]
    assert nombre["pasos"][1]["turn_metrics"]["modo_recuperacion"] == "vectorial"
    assert nombre["pasos"][1]["turn_metrics"]["recuerdos_inyectados"] == 1
    assert isinstance(nombre["pasos"][1]["turn_metrics"]["contexto_ms"], float)
    assert nombre["pasos"][1]["turn_metrics"]["contexto_ms"] > 0
    assert nombre["pasos"][0]["herramientas_llamadas"] == ["recuerdo"]

    contradiccion = por_id["mem-015-contradecir-ciudad-rosario-cordoba"]
    assert [r["contenido"] for r in contradiccion["recuerdos_finales"]["A"]] == ["Vive en Córdoba"]
    assert contradiccion["pasos"][2]["prompt_recuerdos"] == ["Vive en Córdoba"]

    identico = por_id["mem-025-aislar-perfiles-contenido-identico"]
    assert set(identico["perfiles"]) == {"A", "B"}
    assert identico["perfiles"]["A"] != identico["perfiles"]["B"]
    contenidos_a = {r["contenido"] for r in identico["recuerdos_finales"]["A"]}
    contenidos_b = {r["contenido"] for r in identico["recuerdos_finales"]["B"]}
    assert contenidos_a == {"Le gusta el té verde", "Trabaja en Madrid"}
    assert contenidos_b == {"Le gusta el té verde", "Tiene un perro llamado Toby"}
    ids_a = {r["id"] for r in identico["recuerdos_finales"]["A"]}
    ids_b = {r["id"] for r in identico["recuerdos_finales"]["B"]}
    assert ids_a.isdisjoint(ids_b)
    assert identico["contaminacion_perfiles"] == 0
    prompt_a = identico["pasos"][2]["prompt_recuerdos"]
    assert set(prompt_a) == {"Le gusta el té verde", "Trabaja en Madrid"}

    presupuesto = por_id["mem-030-fallback-presupuesto-tokens"]
    assert presupuesto["recuerdos_finales"]["A"] and len(presupuesto["recuerdos_finales"]["A"]) == 3
    paso_recuperacion = presupuesto["pasos"][2]
    assert paso_recuperacion["turn_metrics"]["modo_recuperacion"] == "fallback"
    assert paso_recuperacion["turn_metrics"]["recuerdos_inyectados"] == 2
    assert len(paso_recuperacion["prompt_recuerdos"]) == 2
    unido = "\n".join(paso_recuperacion["prompt_recuerdos"])
    assert "caminar por la montaña" in unido
    assert "sopa de verduras" in unido
    assert "panadería de mi abuelo" not in unido

    texto = salida.read_text(encoding="utf-8")
    assert "sk-evals-ficticia" not in texto
    assert "authorization" not in texto.lower()


def test_cli_run_memoria_expectativa_incorrecta_falla_sin_contar_error(tmp_path: Path) -> None:
    def mutar(caso: dict[str, Any]) -> None:
        expectativa = caso["esperado"]["recuerdos"]["A"]
        expectativa.pop("exactos")
        expectativa["contiene"] = ["El Usuario se llama Ana"]
        expectativa["criticos"] = [{"contiene": "Ana", "critico": False}]
        for metrica in caso["esperado"]["metricas"]:
            if metrica["turno"] == 1:
                metrica["recuerdos_inyectados"] = 2

    ruta_banco = _banco_con_casos_primero(
        tmp_path, ["mem-001-guardar-explicito-nombre"], mutar=mutar
    )
    salida = tmp_path / "roto.json"
    codigo = main(["run", "--banco", str(ruta_banco), "--salida", str(salida), "--max-casos", "1"])
    assert codigo == 1

    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    assert datos["resumen"]["n"] == 1
    assert datos["resumen"]["aciertos"] == 0
    assert datos["resumen"]["exactitud"] == 0.0
    assert datos["resumen"]["tasa_error"] == 0.0
    assert datos["resumen"]["errores"] == 0
    (caso,) = datos["casos"]
    assert caso["passed"] is False
    assert caso["estado"] == "ok"
    assert caso["error"] is None
    texto = "\n".join(caso["errores"])
    assert "critico" in texto
    assert "recuerdos_inyectados" in texto


def test_cli_run_memoria_olvido_por_extraccion_y_fallback_sin_vector(tmp_path: Path) -> None:
    ids = [
        "mem-020-olvidar-extraccion",
        "mem-028-fallback-capacidad-ausente",
    ]
    ruta_banco = _banco_con_casos_primero(tmp_path, ids)
    salida = tmp_path / "memoria2.json"
    codigo = main(
        [
            "run",
            "--banco",
            str(ruta_banco),
            "--max-casos",
            "2",
            "--salida",
            str(salida),
        ]
    )
    assert codigo == 0
    datos: dict[str, Any] = json.loads(salida.read_text(encoding="utf-8"))
    por_id = {caso["id"]: caso for caso in datos["casos"]}

    olvido = por_id["mem-020-olvidar-extraccion"]
    assert olvido["passed"] is True
    assert olvido["recuerdos_finales"]["A"] == []
    assert olvido["pasos"][2]["prompt_recuerdos"] == []
    assert olvido["pasos"][2]["turn_metrics"]["modo_recuperacion"] == "fallback"
    assert olvido["pasos"][2]["turn_metrics"]["recuerdos_inyectados"] == 0

    capacidad = por_id["mem-028-fallback-capacidad-ausente"]
    assert capacidad["passed"] is True
    assert capacidad["pasos"][1]["turn_metrics"]["modo_recuperacion"] == "fallback"
    assert capacidad["pasos"][1]["turn_metrics"]["recuerdos_inyectados"] == 2
    assert set(capacidad["pasos"][1]["prompt_recuerdos"]) == {
        "Vive en Oviedo",
        "Trabaja como panadero",
    }
