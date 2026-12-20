"""Catálogo de Herramientas que Vox puede invocar durante un Turno."""

from app.tools.abrir_web import HERRAMIENTA_ABRIR_WEB
from app.tools.avisos import HERRAMIENTA_RECORDATORIO, HERRAMIENTA_TEMPORIZADOR
from app.tools.clima import crear_herramienta_clima
from app.tools.hora_fecha import HERRAMIENTA_HORA_FECHA
from app.tools.listas import HERRAMIENTA_LISTAS
from app.tools.notas import HERRAMIENTA_NOTAS
from app.tools.recuerdo import HERRAMIENTA_RECUERDO
from app.tools.registro import (
    ContextoHerramientas,
    ErrorHerramienta,
    Herramienta,
    RegistroHerramientas,
    ResultadoHerramienta,
)

__all__ = [
    "ContextoHerramientas",
    "ErrorHerramienta",
    "Herramienta",
    "RegistroHerramientas",
    "ResultadoHerramienta",
    "crear_registro",
]


def crear_registro(
    *, open_meteo_geocoding_url: str, open_meteo_forecast_url: str
) -> RegistroHerramientas:
    """Registro base de Herramientas del servidor, incluida `recuerdo`."""
    return RegistroHerramientas(
        [
            HERRAMIENTA_HORA_FECHA,
            crear_herramienta_clima(
                geocoding_url=open_meteo_geocoding_url,
                forecast_url=open_meteo_forecast_url,
            ),
            HERRAMIENTA_ABRIR_WEB,
            HERRAMIENTA_RECUERDO,
            HERRAMIENTA_NOTAS,
            HERRAMIENTA_LISTAS,
            HERRAMIENTA_TEMPORIZADOR,
            HERRAMIENTA_RECORDATORIO,
        ]
    )
