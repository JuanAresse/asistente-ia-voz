"""Herramienta `hora_fecha`: fecha y hora actuales en la zona horaria del Usuario."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta

DIAS_SEMANA_ES = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)
DIAS_SEMANA_EN = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


class ArgsHoraFecha(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def _offset_formateado(momento: datetime) -> str:
    texto = momento.strftime("%z")
    if len(texto) == 5:
        return f"{texto[:3]}:{texto[3:]}"
    return texto or "+00:00"


async def _ejecutar(contexto: ContextoHerramientas, _: Any) -> ResultadoHerramienta:
    local = contexto.ahora().astimezone(contexto.zona())
    dias = DIAS_SEMANA_EN if contexto.idioma == "en" else DIAS_SEMANA_ES
    datos = {
        "zona_horaria": contexto.zona_horaria,
        "fecha": local.strftime("%Y-%m-%d"),
        "hora": local.strftime("%H:%M"),
        "hora_con_segundos": local.strftime("%H:%M:%S"),
        "dia_semana": dias[local.weekday()],
        "fecha_hora_iso": local.isoformat(timespec="seconds"),
        "utc_offset": _offset_formateado(local),
    }
    return ResultadoHerramienta.exito(datos)


HERRAMIENTA_HORA_FECHA = Herramienta(
    nombre="hora_fecha",
    descripcion=(
        "Devuelve la fecha y la hora actuales en la zona horaria del Usuario. "
        "Úsala cuando el Usuario pregunte la hora o la fecha."
    ),
    modelo_argumentos=ArgsHoraFecha,
    ejecutar=_ejecutar,
)
