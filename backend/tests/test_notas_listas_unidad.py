from typing import Any

import pytest

from app.domain.notas_listas import (
    limpiar_texto,
    normalizar_nombre_lista,
    texto_coincide,
)
from app.tools import ContextoHerramientas, RegistroHerramientas, crear_registro


def registro() -> RegistroHerramientas:
    return crear_registro(
        open_meteo_geocoding_url="https://open-meteo.invalid/v1/search",
        open_meteo_forecast_url="https://open-meteo.invalid/v1/forecast",
    )


def test_limpiar_texto_collapses_whitespace() -> None:
    assert limpiar_texto("  La   wifi\nes casa-123 \t") == "La wifi es casa-123"


@pytest.mark.parametrize(
    "nombre",
    [
        "Lista de la compra",
        "lista de la compra",
        "LISTA DE LA COMPRA",
        "  Lista   de  la compra  ",
        "Listá de la comprá",
    ],
)
def test_normalizar_nombre_lista_ignores_case_accents_and_spacing(nombre: str) -> None:
    assert normalizar_nombre_lista(nombre) == "lista de la compra"


def test_normalizar_nombre_lista_distinguishes_different_names() -> None:
    assert normalizar_nombre_lista("Lista de la compra") != normalizar_nombre_lista("Tareas")
    assert normalizar_nombre_lista("  ") == ""


@pytest.mark.parametrize(
    ("contenido", "consulta", "esperado"),
    [
        ("La wifi es Casa-123", "wifi", True),
        ("La wifi es Casa-123", "WIFI", True),
        ("La wifi es Casa-123", "casa 123", True),
        ("La wifi es Casa-123", "clave", False),
        ("La wifi es Casa-123", "   ", False),
        ("", "wifi", False),
    ],
)
def test_texto_coincide_is_accent_case_and_sign_insensitive(
    contenido: str, consulta: str, esperado: bool
) -> None:
    assert texto_coincide(contenido, consulta) is esperado


def test_notas_and_listas_schemas_are_strict_and_describe_all_actions() -> None:
    definiciones = {
        definicion["function"]["name"]: definicion["function"]
        for definicion in registro().definiciones()
    }

    assert "notas" in definiciones
    assert "listas" in definiciones

    parametros_notas = definiciones["notas"]["parameters"]
    assert parametros_notas["additionalProperties"] is False
    assert parametros_notas["required"] == ["accion"]
    assert parametros_notas["properties"]["accion"]["enum"] == [
        "crear",
        "listar",
        "buscar",
        "borrar",
    ]

    parametros_listas = definiciones["listas"]["parameters"]
    assert parametros_listas["additionalProperties"] is False
    assert parametros_listas["required"] == ["accion"]
    assert parametros_listas["properties"]["accion"]["enum"] == [
        "crear",
        "borrar",
        "listar",
        "listar_elementos",
        "anadir",
        "quitar",
        "marcar",
        "desmarcar",
    ]


@pytest.mark.parametrize(
    "argumentos",
    [
        {},
        {"accion": "crear"},
        {"accion": "crear", "contenido": "   "},
        {"accion": "crear", "contenido": 123},
        {"accion": "crear", "contenido": "ok", "extra": 1},
        {"accion": "buscar"},
        {"accion": "borrar"},
        {"accion": "borrar", "nota_id": "no-es-un-uuid"},
        {"accion": "listar", "contenido": "texto"},
        {"accion": "invalida"},
        "{no es json",
    ],
)
async def test_notas_rejects_invalid_arguments(argumentos: Any) -> None:
    resultado = await registro().ejecutar(
        "notas",
        argumentos,
        ContextoHerramientas(zona_horaria="UTC"),
    )

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == "argumentos_invalidos"


@pytest.mark.parametrize(
    "argumentos",
    [
        {},
        {"accion": "crear"},
        {"accion": "crear", "nombre": "   "},
        {"accion": "crear", "nombre": "Lista", "texto": "algo"},
        {"accion": "crear", "nombre": "Lista", "extra": 1},
        {"accion": "anadir", "nombre": "Lista"},
        {"accion": "anadir", "texto": "leche"},
        {"accion": "quitar", "nombre": "Lista"},
        {"accion": "marcar", "nombre": "Lista"},
        {"accion": "borrar"},
        {"accion": "listar", "nombre": "Lista"},
        {"accion": "listar_elementos", "nombre": "Lista", "texto": "algo"},
        {"accion": "anadir", "nombre": "Lista", "texto": 42},
        {"accion": "invalida"},
    ],
)
async def test_listas_rejects_invalid_arguments(argumentos: Any) -> None:
    resultado = await registro().ejecutar(
        "listas",
        argumentos,
        ContextoHerramientas(zona_horaria="UTC"),
    )

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == "argumentos_invalidos"


async def test_tools_report_unavailable_service_as_structured_error() -> None:
    contexto = ContextoHerramientas(zona_horaria="UTC")

    notas = await registro().ejecutar("notas", {"accion": "listar"}, contexto)
    listas = await registro().ejecutar("listas", {"accion": "listar"}, contexto)

    assert notas.ok is False
    assert notas.error is not None
    assert notas.error.code == "notas_no_disponibles"
    assert listas.ok is False
    assert listas.error is not None
    assert listas.error.code == "listas_no_disponibles"
