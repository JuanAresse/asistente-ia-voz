"""Herramienta `abrir_web`: valida una URL http(s) y solicita la Acción de navegador."""

from typing import Any, cast

from pydantic import BaseModel, ConfigDict, Field

from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta
from app.tools.url_web import UrlWebInvalida, validar_url_web


class ArgsAbrirWeb(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    url: str = Field(min_length=1, max_length=2048)


async def _ejecutar(_: ContextoHerramientas, argumentos: Any) -> ResultadoHerramienta:
    args = cast(ArgsAbrirWeb, argumentos)
    try:
        url = validar_url_web(args.url)
    except UrlWebInvalida as exc:
        return ResultadoHerramienta.fallo("url_invalida", str(exc))
    return ResultadoHerramienta.exito({"url": url, "accion": "abrir_pestana"}, accion_navegador=url)


HERRAMIENTA_ABRIR_WEB = Herramienta(
    nombre="abrir_web",
    descripcion=(
        "Solicita abrir una página web en una pestaña nueva del navegador del Usuario. "
        "Pasa una URL completa con esquema http:// o https://. Solo se permiten http y https."
    ),
    modelo_argumentos=ArgsAbrirWeb,
    ejecutar=_ejecutar,
)
