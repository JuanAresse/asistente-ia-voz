from datetime import UTC, datetime

import pytest

from app.tools import ContextoHerramientas, RegistroHerramientas, crear_registro
from app.tools.url_web import UrlWebInvalida, validar_url_web


def contexto(*, zona_horaria: str = "Europe/Madrid", idioma: str = "es") -> ContextoHerramientas:
    return ContextoHerramientas(
        zona_horaria=zona_horaria,
        idioma=idioma,
        reloj=lambda: datetime(2026, 12, 20, 9, 30, 15, tzinfo=UTC),
    )


def registro(*, busqueda_web_nativa: bool = False) -> RegistroHerramientas:
    return crear_registro(
        open_meteo_geocoding_url="https://open-meteo.invalid/v1/search",
        open_meteo_forecast_url="https://open-meteo.invalid/v1/forecast",
        busqueda_web_nativa=busqueda_web_nativa,
    )


def test_tool_schemas_are_json_schemas_with_strict_objects() -> None:
    definiciones = {
        definicion["function"]["name"]: definicion for definicion in registro().definiciones()
    }

    assert set(definiciones) == {
        "hora_fecha",
        "clima",
        "abrir_web",
        "recuerdo",
        "notas",
        "listas",
        "temporizador",
        "recordatorio",
    }
    assert all(definicion["type"] == "function" for definicion in definiciones.values())
    parametros_clima = definiciones["clima"]["function"]["parameters"]
    assert parametros_clima["type"] == "object"
    assert parametros_clima["additionalProperties"] is False
    assert parametros_clima["required"] == ["ciudad"]
    assert parametros_clima["properties"]["ciudad"]["type"] == "string"

    parametros_web = definiciones["abrir_web"]["function"]["parameters"]
    assert parametros_web["additionalProperties"] is False
    assert parametros_web["required"] == ["url"]
    assert parametros_web["properties"]["url"]["type"] == "string"

    parametros_recuerdo = definiciones["recuerdo"]["function"]["parameters"]
    assert parametros_recuerdo["additionalProperties"] is False
    assert set(parametros_recuerdo["required"]) == {"accion", "contenido"}
    assert parametros_recuerdo["properties"]["accion"]["enum"] == ["guardar", "olvidar"]

    parametros_hora = definiciones["hora_fecha"]["function"]["parameters"]
    assert parametros_hora["type"] == "object"
    assert parametros_hora["additionalProperties"] is False


@pytest.mark.parametrize(
    ("nombre", "argumentos", "codigo"),
    [
        ("clima", {}, "argumentos_invalidos"),
        ("clima", {"ciudad": "Madrid", "pais": "España"}, "argumentos_invalidos"),
        ("clima", {"ciudad": 123}, "argumentos_invalidos"),
        ("clima", {"ciudad": "   "}, "argumentos_invalidos"),
        ("clima", "{no es json", "argumentos_invalidos"),
        ("clima", "[]", "argumentos_invalidos"),
        ("abrir_web", {}, "argumentos_invalidos"),
        ("abrir_web", {"url": 42}, "argumentos_invalidos"),
        ("recuerdo", {}, "argumentos_invalidos"),
        ("recuerdo", {"accion": "borrar", "contenido": "algo"}, "argumentos_invalidos"),
        ("recuerdo", {"accion": "guardar", "contenido": "   "}, "argumentos_invalidos"),
        (
            "recuerdo",
            {"accion": "guardar", "contenido": "algo", "extra": 1},
            "argumentos_invalidos",
        ),
        ("hora_fecha", {"zona": "UTC"}, "argumentos_invalidos"),
        ("no_existe", {}, "herramienta_desconocida"),
    ],
)
async def test_registro_rejects_invalid_arguments_and_unknown_tools(
    nombre: str, argumentos: str | dict[str, object], codigo: str
) -> None:
    resultado = await registro().ejecutar(nombre, argumentos, contexto())

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == codigo
    assert resultado.para_modelo() == {
        "ok": False,
        "error": {"code": codigo, "message": resultado.error.message},
    }
    assert resultado.accion_navegador is None


@pytest.mark.parametrize(
    ("entrada", "esperada"),
    [
        ("http://example.com", "http://example.com"),
        ("https://example.com/ruta?q=1#seccion", "https://example.com/ruta?q=1#seccion"),
        ("https://sub.dominio.example:8443/a", "https://sub.dominio.example:8443/a"),
        ("  https://es.wikipedia.org/wiki/España  ", "https://es.wikipedia.org/wiki/España"),
    ],
)
def test_validar_url_web_accepts_http_and_https(entrada: str, esperada: str) -> None:
    assert validar_url_web(entrada) == esperada


@pytest.mark.parametrize(
    "entrada",
    [
        "javascript:alert(1)",
        "JAVASCRIPT:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "file:///etc/passwd",
        "ftp://example.com/archivo",
        "vbscript:msgbox(1)",
        "example.com",
        "//example.com",
        "http://",
        "https:///ruta",
        "",
        "   ",
        "https://example.com/a b",
        "https://example.com/\ninyectado",
        "https://example.com\\@evil.example",
        "http://usuario:clave@example.com",
    ],
)
def test_validar_url_web_rejects_unsafe_and_invalid_urls(entrada: str) -> None:
    with pytest.raises(UrlWebInvalida):
        validar_url_web(entrada)


async def test_hora_fecha_uses_injected_clock_and_user_timezone() -> None:
    resultado = await registro().ejecutar("hora_fecha", {}, contexto())

    assert resultado.ok is True
    assert resultado.datos == {
        "zona_horaria": "Europe/Madrid",
        "fecha": "2026-12-20",
        "hora": "10:30",
        "hora_con_segundos": "10:30:15",
        "dia_semana": "domingo",
        "fecha_hora_iso": "2026-12-20T10:30:15+01:00",
        "utc_offset": "+01:00",
    }


async def test_hora_fecha_localizes_weekday_and_falls_back_to_utc() -> None:
    en = await registro().ejecutar(
        "hora_fecha", {}, contexto(zona_horaria="America/New_York", idioma="en")
    )
    assert en.ok is True
    assert en.datos["hora"] == "04:30"
    assert en.datos["dia_semana"] == "Sunday"
    assert en.datos["utc_offset"] == "-05:00"

    invalida = await registro().ejecutar("hora_fecha", {}, contexto(zona_horaria="Marte/Olimpo"))
    assert invalida.ok is True
    assert invalida.datos["hora"] == "09:30"
    assert invalida.datos["utc_offset"] == "+00:00"


async def test_abrir_web_accepts_https_and_rejects_dangerous_schemes() -> None:
    valida = await registro().ejecutar(
        "abrir_web", {"url": "https://example.com/articulo"}, contexto()
    )
    assert valida.ok is True
    assert valida.accion_navegador == "https://example.com/articulo"
    assert valida.datos == {"url": "https://example.com/articulo", "accion": "abrir_pestana"}
    assert valida.para_modelo() == {
        "ok": True,
        "resultado": {"url": "https://example.com/articulo", "accion": "abrir_pestana"},
    }

    rechazada = await registro().ejecutar("abrir_web", {"url": "javascript:alert(1)"}, contexto())
    assert rechazada.ok is False
    assert rechazada.error is not None
    assert rechazada.error.code == "url_invalida"
    assert rechazada.accion_navegador is None


def test_buscar_web_is_only_registered_when_native_search_capability_is_active() -> None:
    sin_capacidad = {d["function"]["name"] for d in registro().definiciones()}
    con_capacidad = {
        d["function"]["name"]: d["function"]
        for d in registro(busqueda_web_nativa=True).definiciones()
    }

    assert "buscar_web" not in sin_capacidad
    assert "buscar_web" in con_capacidad
    parametros = con_capacidad["buscar_web"]["parameters"]
    assert parametros["type"] == "object"
    assert parametros["additionalProperties"] is False
    assert parametros["required"] == ["consulta"]
    assert parametros["properties"]["consulta"]["type"] == "string"


@pytest.mark.parametrize(
    "argumentos",
    [
        {},
        {"consulta": "   "},
        {"consulta": 42},
        {"consulta": "algo", "extra": True},
        "{no es json",
    ],
)
async def test_buscar_web_rejects_invalid_arguments(
    argumentos: str | dict[str, object],
) -> None:
    resultado = await registro(busqueda_web_nativa=True).ejecutar(
        "buscar_web", argumentos, contexto()
    )

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == "argumentos_invalidos"


async def test_buscar_web_without_provider_returns_structured_error() -> None:
    resultado = await registro(busqueda_web_nativa=True).ejecutar(
        "buscar_web", {"consulta": "noticias"}, contexto()
    )

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == "busqueda_no_disponible"
    assert resultado.fuentes == []
