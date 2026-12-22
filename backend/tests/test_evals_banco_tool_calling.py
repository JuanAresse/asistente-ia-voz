"""Validación offline y composición del banco tool_calling v1 (50 casos)."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any

from evals.esquema import (
    BANCOS_DIR,
    HERRAMIENTAS_REGISTRO,
    cargar_banco,
    manifiesto_de,
    sha256_banco,
    validar_archivo,
)

RUTA_BANCO = BANCOS_DIR / "tool_calling.json"

CATEGORIAS_MINIMAS: dict[str, int] = {
    "una_herramienta": 15,
    "multi_herramienta": 6,
    "sin_herramienta": 4,
    "argumentos_invalidos": 5,
    "error_estructurado": 5,
    "buscar_web_desactivada": 2,
    "limite_iteraciones": 2,
}


def _banco() -> dict[str, Any]:
    return cargar_banco(RUTA_BANCO)


def _casos() -> list[dict[str, Any]]:
    casos: list[dict[str, Any]] = _banco()["casos"]
    return casos


def _llamadas(caso: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    llamadas: list[tuple[str, dict[str, Any]]] = []
    for reply in caso["guion_fake"]["chat_replies"]:
        for call in reply.get("tool_calls", []):
            argumentos = call.get("arguments", {})
            if isinstance(argumentos, str):
                argumentos = json.loads(argumentos or "{}")
            llamadas.append((str(call["name"]), dict(argumentos)))
    return llamadas


def _efectos(caso: dict[str, Any]) -> list[dict[str, Any]]:
    efectos: list[dict[str, Any]] = caso["esperado"].get("efectos", [])
    return efectos


def test_banco_tool_calling_tiene_50_casos_unicos_y_manifiesto_valido() -> None:
    banco = _banco()
    assert validar_archivo(RUTA_BANCO) == []
    assert banco["schema_version"] == 1
    assert banco["banco"] == "tool_calling"
    assert banco["version"] == 1
    assert "MIT" in banco["descripcion"]
    casos = banco["casos"]
    assert len(casos) == 50
    ids = [caso["id"] for caso in casos]
    assert len(ids) == 50
    assert len(set(ids)) == 50
    assert banco["manifiesto"] == manifiesto_de(banco)
    assert banco["manifiesto"]["n_casos"] == 50
    assert banco["manifiesto"]["sha256"] == sha256_banco(banco)
    assert banco["manifiesto"]["categorias"] == sorted({caso["categoria"] for caso in casos})


def test_banco_tool_calling_cumple_composicion_minima_por_categoria() -> None:
    conteo = Counter(caso["categoria"] for caso in _casos())
    assert set(conteo) == set(CATEGORIAS_MINIMAS)
    for categoria, minimo in CATEGORIAS_MINIMAS.items():
        assert conteo[categoria] >= minimo, f"{categoria}: {conteo[categoria]} < {minimo}"
    assert sum(conteo.values()) == 50


def test_banco_tool_calling_tiene_al_menos_20_por_ciento_en_ingles() -> None:
    casos = _casos()
    en = [caso for caso in casos if caso.get("idioma") == "en"]
    assert len(en) >= 10
    assert len(en) / len(casos) >= 0.20
    assert {caso["categoria"] for caso in en} == set(CATEGORIAS_MINIMAS)
    assert all(caso.get("idioma") in {"es", "en"} for caso in casos)


def test_banco_tool_calling_cubre_las_herramientas_y_sus_acciones() -> None:
    nombres = {
        herramienta["nombre"]
        for caso in _casos()
        for herramienta in caso["esperado"]["herramientas"]
    }
    assert nombres == set(HERRAMIENTAS_REGISTRO)

    acciones: dict[str, set[str]] = {}
    for caso in _casos():
        for nombre, argumentos in _llamadas(caso):
            accion = argumentos.get("accion")
            if isinstance(accion, str):
                acciones.setdefault(nombre, set()).add(accion)
    assert {"crear", "listar", "cancelar"} <= acciones["temporizador"]
    assert {"crear", "listar", "cancelar"} <= acciones["recordatorio"]
    assert {"crear", "listar", "buscar", "borrar"} <= acciones["notas"]
    assert {"crear", "anadir", "quitar", "marcar", "listar"} <= acciones["listas"]
    assert {"guardar", "olvidar"} <= acciones["recuerdo"]

    recordatorios = [
        argumentos
        for caso in _casos()
        for nombre, argumentos in _llamadas(caso)
        if nombre == "recordatorio" and argumentos.get("accion") == "crear"
    ]
    assert any(argumentos.get("fecha_hora") for argumentos in recordatorios)
    assert any(
        any(clave in argumentos for clave in ("en_segundos", "en_minutos", "en_horas", "en_dias"))
        for argumentos in recordatorios
    )

    with_weather = [
        caso for caso in _casos() if any(nombre == "clima" for nombre, _ in _llamadas(caso))
    ]
    assert len(with_weather) >= 3
    with_web_search = [
        caso for caso in _casos() if any(nombre == "buscar_web" for nombre, _ in _llamadas(caso))
    ]
    assert len(with_web_search) >= 4


def test_banco_tool_calling_clasifica_las_categorias_con_expectativas_coherentes() -> None:
    casos = _casos()
    for caso in casos:
        esperado = caso["esperado"]
        herramientas = esperado["herramientas"]
        llamadas = _llamadas(caso)
        categoria = caso["categoria"]
        assert [h["nombre"] for h in herramientas] == [nombre for nombre, _ in llamadas]
        assert esperado["estado_turno"] == "completado"
        assert esperado.get("texto_no_vacio") is True
        if categoria == "una_herramienta":
            assert len(herramientas) == 1
            assert herramientas[0].get("resultado", {"ok": True})["ok"] is True
        elif categoria == "multi_herramienta":
            assert len(herramientas) >= 2
        elif categoria == "sin_herramienta":
            assert esperado["sin_herramientas"] is True
            assert herramientas == []
        elif categoria in {"argumentos_invalidos", "error_estructurado"}:
            assert any(h.get("resultado", {"ok": True})["ok"] is False for h in herramientas)
        elif categoria == "buscar_web_desactivada":
            assert caso["guion_fake"]["proveedor"]["usar_busqueda_web_nativa"] is False
            assert herramientas[0]["nombre"] == "buscar_web"
            assert herramientas[0]["resultado"] == {
                "ok": False,
                "error": "herramienta_desconocida",
            }
        elif categoria == "limite_iteraciones":
            assert len(herramientas) >= 5
            assert esperado["pasos_min"] == 5
            assert esperado["pasos_max"] == 5
            assert any(
                efecto
                == {
                    "tipo": "log",
                    "evento": "tool_limit_reached",
                    "iguales": {"max_iterations": 5},
                }
                for efecto in _efectos(caso)
            )

    multi_paso = [
        caso
        for caso in casos
        if caso["categoria"] == "multi_herramienta" and len(caso["guion_fake"]["chat_replies"]) >= 3
    ]
    assert len(multi_paso) >= 2


def test_banco_tool_calling_tiene_los_efectos_observables_esperados() -> None:
    todas = [(caso, efecto) for caso in _casos() for efecto in _efectos(caso)]
    eventos = {
        (efecto["evento"], efecto.get("iguales", {}).get("url"))
        for _, efecto in todas
        if efecto["tipo"] == "evento"
    }
    assert ("browser.action", "https://example.com") in eventos
    assert any(
        efecto["tipo"] == "evento" and efecto["evento"] == "web.sources" for _, efecto in todas
    )
    rutas = {efecto["ruta"].split("?", 1)[0] for _, efecto in todas if efecto["tipo"] == "api"}
    assert {"/api/notes", "/api/lists", "/api/memories", "/api/avisos"} <= rutas
    assert any(
        efecto["tipo"] == "herramientas_ofrecidas_no_incluye"
        and efecto["herramientas"] == ["buscar_web"]
        for _, efecto in todas
    )
    assert any(
        efecto["tipo"] == "herramientas_ofrecidas_incluye"
        and "buscar_web" in efecto["herramientas"]
        for _, efecto in todas
    )
    assert any(efecto["tipo"] == "api" and efecto.get("no_contiene") for _, efecto in todas)


def test_banco_tool_calling_no_contiene_claves_ni_credenciales() -> None:
    texto = RUTA_BANCO.read_text(encoding="utf-8")
    assert "sk-" not in texto
    assert "Bearer " not in texto
    assert "authorization" not in texto.lower()
