from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.domain.avisos import (
    MAX_DURACION_SEGUNDOS,
    FechaInvalida,
    FechaPasada,
    calcular_due_at_recordatorio,
    calcular_due_at_temporizador,
    formatear_anuncio_aviso,
    parsear_fecha_hora_local,
)
from app.tools import ContextoHerramientas, RegistroHerramientas, crear_registro


def ahora_fijo() -> datetime:
    return datetime(2026, 12, 20, 9, 30, 15, tzinfo=UTC)


def contexto(*, zona_horaria: str = "Europe/Madrid", idioma: str = "es") -> ContextoHerramientas:
    return ContextoHerramientas(
        zona_horaria=zona_horaria,
        idioma=idioma,
        reloj=ahora_fijo,
    )


def registro() -> RegistroHerramientas:
    return crear_registro(
        open_meteo_geocoding_url="https://open-meteo.invalid/v1/search",
        open_meteo_forecast_url="https://open-meteo.invalid/v1/forecast",
    )


def test_avisos_tool_schemas_are_strict_and_describe_actions() -> None:
    definiciones = {
        definicion["function"]["name"]: definicion["function"]
        for definicion in registro().definiciones()
    }

    assert "temporizador" in definiciones
    assert "recordatorio" in definiciones

    temporizador = definiciones["temporizador"]["parameters"]
    assert temporizador["additionalProperties"] is False
    assert temporizador["required"] == ["accion"]
    assert temporizador["properties"]["accion"]["enum"] == ["crear", "listar", "cancelar"]
    assert "duracion_segundos" in temporizador["properties"]
    assert "etiqueta" in temporizador["properties"]
    assert "aviso_id" in temporizador["properties"]

    recordatorio = definiciones["recordatorio"]["parameters"]
    assert recordatorio["additionalProperties"] is False
    assert recordatorio["required"] == ["accion"]
    assert recordatorio["properties"]["accion"]["enum"] == ["crear", "listar", "cancelar"]
    for campo in ("texto", "fecha_hora", "en_segundos", "en_minutos", "en_horas", "en_dias"):
        assert campo in recordatorio["properties"]
    assert "aviso_id" in recordatorio["properties"]


@pytest.mark.parametrize(
    "argumentos",
    [
        {},
        {"accion": "crear"},
        {"accion": "crear", "duracion_segundos": 0},
        {"accion": "crear", "duracion_segundos": -5},
        {"accion": "crear", "duracion_segundos": True},
        {"accion": "crear", "duracion_segundos": MAX_DURACION_SEGUNDOS + 1},
        {"accion": "crear", "duracion_segundos": "60"},
        {"accion": "crear", "duracion_segundos": 60, "etiqueta": "   "},
        {"accion": "crear", "duracion_segundos": 60, "aviso_id": "x"},
        {"accion": "crear", "duracion_segundos": 60, "extra": 1},
        {"accion": "listar", "duracion_segundos": 60},
        {"accion": "listar", "etiqueta": "Pasta"},
        {"accion": "cancelar"},
        {"accion": "cancelar", "aviso_id": "no-es-uuid"},
        {"accion": "cancelar", "aviso_id": "11111111-1111-4111-8111-111111111111", "etiqueta": "x"},
        {"accion": "invalida"},
        "{no es json",
    ],
)
async def test_temporizador_rejects_invalid_arguments(argumentos: Any) -> None:
    resultado = await registro().ejecutar("temporizador", argumentos, contexto())

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == "argumentos_invalidos"


@pytest.mark.parametrize(
    "argumentos",
    [
        {},
        {"accion": "crear"},
        {"accion": "crear", "texto": "Llamar"},
        {"accion": "crear", "texto": "   ", "en_minutos": 5},
        {"accion": "crear", "texto": "Llamar", "en_minutos": 0},
        {"accion": "crear", "texto": "Llamar", "en_minutos": 5, "en_horas": 1},
        {
            "accion": "crear",
            "texto": "Llamar",
            "en_minutos": 5,
            "fecha_hora": "2026-12-21T09:00",
        },
        {"accion": "crear", "texto": "Llamar", "en_dias": 1, "extra": 1},
        {"accion": "crear", "texto": "Llamar", "en_minutos": 5, "aviso_id": "x"},
        {"accion": "listar", "texto": "Llamar"},
        {"accion": "listar", "en_horas": 2},
        {"accion": "cancelar"},
        {"accion": "cancelar", "aviso_id": "no-es-uuid"},
        {
            "accion": "cancelar",
            "aviso_id": "11111111-1111-4111-8111-111111111111",
            "texto": "Llamar",
        },
        {"accion": "invalida"},
        "{no es json",
    ],
)
async def test_recordatorio_rejects_invalid_arguments(argumentos: Any) -> None:
    resultado = await registro().ejecutar("recordatorio", argumentos, contexto())

    assert resultado.ok is False
    assert resultado.error is not None
    assert resultado.error.code == "argumentos_invalidos"


async def test_aviso_tools_report_unavailable_service_as_structured_error() -> None:
    contexto_sin_servicio = ContextoHerramientas(zona_horaria="UTC")

    temporizador = await registro().ejecutar(
        "temporizador", {"accion": "listar"}, contexto_sin_servicio
    )
    recordatorio = await registro().ejecutar(
        "recordatorio", {"accion": "listar"}, contexto_sin_servicio
    )

    assert temporizador.ok is False
    assert temporizador.error is not None
    assert temporizador.error.code == "avisos_no_disponibles"
    assert recordatorio.ok is False
    assert recordatorio.error is not None
    assert recordatorio.error.code == "avisos_no_disponibles"


def test_parsear_fecha_hora_local_interpreta_ingenuas_en_la_zona_del_usuario() -> None:
    invierno = parsear_fecha_hora_local("2026-12-20T12:00", "Europe/Madrid")
    verano = parsear_fecha_hora_local("2026-07-01T12:00", "Europe/Madrid")
    nueva_york_invierno = parsear_fecha_hora_local("2026-12-20T09:00", "America/New_York")
    nueva_york_verano = parsear_fecha_hora_local("2026-07-01T09:00", "America/New_York")

    assert invierno == datetime(2026, 12, 20, 11, 0, tzinfo=UTC)
    assert verano == datetime(2026, 7, 1, 10, 0, tzinfo=UTC)
    assert nueva_york_invierno == datetime(2026, 12, 20, 14, 0, tzinfo=UTC)
    assert nueva_york_verano == datetime(2026, 7, 1, 13, 0, tzinfo=UTC)


def test_parsear_fecha_hora_local_respeta_offset_explicito_y_zona_invalida() -> None:
    con_offset = parsear_fecha_hora_local("2026-12-20T12:00:00+02:00", "Europe/Madrid")
    con_z = parsear_fecha_hora_local("2026-12-20T12:00:00Z", "Europe/Madrid")
    zona_invalida = parsear_fecha_hora_local("2026-12-20T12:00", "Marte/Olimpo")

    assert con_offset == datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    assert con_z == datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    assert zona_invalida == datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize("texto", ["", "   ", "mañana por la tarde", "2026-13-40T99:00"])
def test_parsear_fecha_hora_local_rechaza_formatos_invalidos(texto: str) -> None:
    with pytest.raises(FechaInvalida):
        parsear_fecha_hora_local(texto, "Europe/Madrid")


def test_calcular_due_at_recordatorio_rechaza_fechas_pasadas_o_iguales() -> None:
    with pytest.raises(FechaPasada):
        calcular_due_at_recordatorio(ahora_fijo(), "Europe/Madrid", fecha_hora="2026-12-20T10:00")
    with pytest.raises(FechaPasada):
        calcular_due_at_recordatorio(ahora_fijo(), "Europe/Madrid", fecha_hora="2026-12-20T10:30")
    with pytest.raises(FechaPasada):
        calcular_due_at_recordatorio(
            ahora_fijo(), "Europe/Madrid", fecha_hora="2026-12-20T09:30:15+00:00"
        )


def test_calcular_due_at_recordatorio_relativo_suma_duraciones_en_utc() -> None:
    base = ahora_fijo()

    assert calcular_due_at_recordatorio(base, "Europe/Madrid", en_segundos=45) == base + timedelta(
        seconds=45
    )
    assert calcular_due_at_recordatorio(base, "Europe/Madrid", en_minutos=20) == base + timedelta(
        minutes=20
    )
    assert calcular_due_at_recordatorio(base, "Europe/Madrid", en_horas=2) == base + timedelta(
        hours=2
    )
    assert calcular_due_at_recordatorio(base, "Europe/Madrid", en_dias=1) == base + timedelta(
        days=1
    )


def test_calcular_due_at_recordatorio_rechaza_combinaciones_invalidas() -> None:
    base = ahora_fijo()

    with pytest.raises(FechaInvalida):
        calcular_due_at_recordatorio(base, "UTC")
    with pytest.raises(FechaInvalida):
        calcular_due_at_recordatorio(base, "UTC", fecha_hora="2026-12-21T09:00", en_minutos=5)
    with pytest.raises(FechaInvalida):
        calcular_due_at_recordatorio(base, "UTC", en_minutos=5, en_horas=1)
    with pytest.raises(FechaInvalida):
        calcular_due_at_recordatorio(base, "UTC", en_dias=31)


def test_calcular_due_at_temporizador_valida_duracion() -> None:
    base = ahora_fijo()

    assert calcular_due_at_temporizador(base, 300) == base + timedelta(minutes=5)
    assert calcular_due_at_temporizador(base, 1) == base + timedelta(seconds=1)
    assert calcular_due_at_temporizador(base, MAX_DURACION_SEGUNDOS) == base + timedelta(
        seconds=MAX_DURACION_SEGUNDOS
    )
    for invalida in (0, -1, True, MAX_DURACION_SEGUNDOS + 1):
        with pytest.raises(FechaInvalida):
            calcular_due_at_temporizador(base, invalida)


@pytest.mark.parametrize(
    ("tipo", "texto", "idioma", "esperado"),
    [
        ("recordatorio", "Llamar al dentista", "es", "Recordatorio: Llamar al dentista"),
        ("recordatorio", "Call the dentist", "en", "Reminder: Call the dentist"),
        ("temporizador", "Pasta", "es", "Temporizador: Pasta"),
        ("temporizador", "Pasta", "en", "Timer: Pasta"),
        ("temporizador", "  Temporizador  ", "es", "Temporizador"),
        ("temporizador", "timer", "en", "Timer"),
        ("recordatorio", "   ", "es", "Recordatorio"),
    ],
)
def test_formatear_anuncio_aviso_localiza_el_prefijo(
    tipo: str, texto: str, idioma: str, esperado: str
) -> None:
    assert formatear_anuncio_aviso(tipo, texto, idioma) == esperado
