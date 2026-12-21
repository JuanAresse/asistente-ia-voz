"""Herramienta `buscar_web`: búsqueda web del Proveedor (Responses API u OpenCode Console)."""

from __future__ import annotations

from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.providers.openai_provider import ProveedorError
from app.providers.runtime import buscar_web_nativa, buscar_web_opencode
from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta

MENSAJES_ERROR_ES: dict[str, str] = {
    "clave_invalida": "La búsqueda web no está disponible: la Clave del Proveedor no es válida.",
    "sin_saldo": "La búsqueda web no está disponible: el Proveedor no tiene saldo.",
    "limite_velocidad": (
        "La búsqueda web está limitada por el Proveedor; inténtalo de nuevo en unos segundos."
    ),
    "proveedor_no_disponible": ("No se pudo conectar con el Proveedor para buscar en la web."),
    "tiempo_agotado": "El Proveedor tardó demasiado en completar la búsqueda web.",
    "peticion_invalida": "El Proveedor rechazó la búsqueda web.",
    "respuesta_invalida": "El Proveedor devolvió una respuesta de búsqueda no válida.",
    "busqueda_no_disponible": "La búsqueda web nativa no está disponible en esta sesión.",
}

MENSAJES_ERROR_EN: dict[str, str] = {
    "clave_invalida": "Web search is unavailable: the provider key is not valid.",
    "sin_saldo": "Web search is unavailable: the provider has no balance.",
    "limite_velocidad": (
        "Web search is being rate limited by the provider; try again in a few seconds."
    ),
    "proveedor_no_disponible": "Could not reach the provider to search the web.",
    "tiempo_agotado": "The provider took too long to complete the web search.",
    "peticion_invalida": "The provider rejected the web search.",
    "respuesta_invalida": "The provider returned an invalid web search response.",
    "busqueda_no_disponible": "Native web search is not available in this session.",
}


class ArgsBuscarWeb(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    consulta: str = Field(min_length=1, max_length=500)

    @field_validator("consulta")
    @classmethod
    def _no_vacia(cls, value: str) -> str:
        limpia = value.strip()
        if not limpia:
            raise ValueError("La consulta no puede estar vacía")
        return limpia


def _mensaje_error(codigo: str, idioma: str) -> str:
    mensajes = MENSAJES_ERROR_EN if idioma == "en" else MENSAJES_ERROR_ES
    return mensajes.get(codigo, mensajes["peticion_invalida"])


async def _ejecutar(contexto: ContextoHerramientas, argumentos: Any) -> ResultadoHerramienta:
    args = cast(ArgsBuscarWeb, argumentos)
    proveedor = contexto.proveedor
    if proveedor is None or not proveedor.capacidades.busqueda_web_nativa:
        return ResultadoHerramienta.fallo(
            "busqueda_no_disponible", _mensaje_error("busqueda_no_disponible", contexto.idioma)
        )
    try:
        if proveedor.busqueda_web_modo == "nativa":
            respuesta = await buscar_web_nativa(
                proveedor,
                consulta=args.consulta,
                idioma=contexto.idioma,
            )
        elif proveedor.busqueda_web_modo == "opencode":
            respuesta = await buscar_web_opencode(
                proveedor,
                consulta=args.consulta,
                idioma=contexto.idioma,
            )
        else:
            return ResultadoHerramienta.fallo(
                "busqueda_no_disponible", _mensaje_error("busqueda_no_disponible", contexto.idioma)
            )
    except ProveedorError as exc:
        return ResultadoHerramienta.fallo(exc.code, _mensaje_error(exc.code, contexto.idioma))
    if not respuesta.texto and not respuesta.fuentes:
        return ResultadoHerramienta.fallo(
            "respuesta_invalida", _mensaje_error("respuesta_invalida", contexto.idioma)
        )
    fuentes = [fuente.como_dict() for fuente in respuesta.fuentes]
    return ResultadoHerramienta.exito(
        {
            "consulta": args.consulta,
            "respuesta": respuesta.texto,
            "fuentes": fuentes,
        },
        fuentes=fuentes,
    )


HERRAMIENTA_BUSCAR_WEB = Herramienta(
    nombre="buscar_web",
    descripcion=(
        "Busca información actual en la web usando la búsqueda web del Proveedor. "
        "Devuelve resultados con las fuentes citadas y su título y URL. "
        "Úsala cuando el Usuario pregunte por información actual o noticias. "
        "Parámetro: consulta (pregunta o tema a buscar)."
    ),
    modelo_argumentos=ArgsBuscarWeb,
    ejecutar=_ejecutar,
)
