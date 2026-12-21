"""Herramienta `recuerdo`: guardar u olvidar Recuerdos explícitos al momento."""

from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.logging import log_event
from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta


class ArgsRecuerdo(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    accion: Literal["guardar", "olvidar"]
    contenido: str = Field(min_length=1, max_length=1000)

    @field_validator("contenido")
    @classmethod
    def _no_vacio(cls, value: str) -> str:
        limpio = value.strip()
        if not limpio:
            raise ValueError("El contenido no puede estar vacío")
        return limpio


async def _ejecutar(contexto: ContextoHerramientas, argumentos: Any) -> ResultadoHerramienta:
    args = cast(ArgsRecuerdo, argumentos)
    servicio = contexto.servicio_recuerdos
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "memoria_no_disponible", "La Memoria no está disponible en esta sesión"
        )
    try:
        if args.accion == "guardar":
            recuerdo = await servicio.guardar(
                args.contenido,
                origen_turno_id=contexto.turno_id,
                metricas=contexto.metricas,
            )
            mensaje = "Memory saved." if contexto.idioma == "en" else "Recuerdo guardado."
            return ResultadoHerramienta.exito(
                {
                    "accion": "guardar",
                    "estado": "guardado",
                    "contenido": recuerdo.contenido,
                    "mensaje": mensaje,
                }
            )
        olvidado = await servicio.olvidar(args.contenido, metricas=contexto.metricas)
        if olvidado is None:
            return ResultadoHerramienta.fallo(
                "recuerdo_no_encontrado", "No se encontró ese Recuerdo en el Perfil"
            )
        mensaje = "Memory forgotten." if contexto.idioma == "en" else "Recuerdo olvidado."
        return ResultadoHerramienta.exito(
            {
                "accion": "olvidar",
                "estado": "olvidado",
                "contenido": olvidado.contenido,
                "mensaje": mensaje,
            }
        )
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="recuerdo",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo(
            "memoria_no_disponible", "No se pudo actualizar la Memoria"
        )


HERRAMIENTA_RECUERDO = Herramienta(
    nombre="recuerdo",
    descripcion=(
        "Guarda u olvida un Recuerdo explícito del Usuario («recuerda que…», «olvida que…») "
        "al momento. Parámetros: accion ('guardar' u 'olvidar') y contenido (hecho o "
        "preferencia que se guarda o se olvida)."
    ),
    modelo_argumentos=ArgsRecuerdo,
    ejecutar=_ejecutar,
)
