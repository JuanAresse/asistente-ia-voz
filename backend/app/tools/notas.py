"""Herramienta `notas`: crear, listar, buscar y borrar Notas del Perfil."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal, cast

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

from app.domain.notas_listas import NotaNoEncontrada
from app.logging import log_event
from app.models import Nota
from app.tools.registro import ContextoHerramientas, Herramienta, ResultadoHerramienta


def _uuid_estricto(valor: object) -> uuid.UUID:
    if isinstance(valor, uuid.UUID):
        return valor
    if isinstance(valor, str):
        try:
            return uuid.UUID(valor.strip())
        except ValueError as exc:
            raise ValueError("El identificador no es un UUID válido") from exc
    raise ValueError("El identificador debe ser un UUID en texto")


UuidTexto = Annotated[uuid.UUID, BeforeValidator(_uuid_estricto)]


class ArgsNotas(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    accion: Literal["crear", "listar", "buscar", "borrar"]
    contenido: str | None = Field(default=None, max_length=2000)
    consulta: str | None = Field(default=None, max_length=2000)
    nota_id: UuidTexto | None = None

    @field_validator("contenido", "consulta")
    @classmethod
    def _no_vacio(cls, value: str | None) -> str | None:
        if value is None:
            return None
        limpio = value.strip()
        if not limpio:
            raise ValueError("El texto no puede estar vacío")
        return limpio

    @model_validator(mode="after")
    def _coherente(self) -> ArgsNotas:
        if self.accion == "crear":
            if self.contenido is None:
                raise ValueError("Para crear una Nota hace falta contenido")
            if self.consulta is not None or self.nota_id is not None:
                raise ValueError("Crear solo acepta contenido")
        elif self.accion == "listar":
            if any(valor is not None for valor in (self.contenido, self.consulta, self.nota_id)):
                raise ValueError("Listar no acepta contenido, consulta ni nota_id")
        elif self.accion == "buscar":
            if self.consulta is None:
                raise ValueError("Para buscar una Nota hace falta consulta")
            if self.contenido is not None or self.nota_id is not None:
                raise ValueError("Buscar solo acepta consulta")
        elif self.nota_id is None and self.contenido is None and self.consulta is None:
            raise ValueError("Para borrar una Nota indica nota_id o contenido")
        return self


def _nota_a_dict(nota: Nota) -> dict[str, Any]:
    return {
        "id": str(nota.id),
        "contenido": nota.contenido,
        "creado_en": nota.creado_en.isoformat(),
        "actualizado_en": nota.actualizado_en.isoformat(),
    }


async def _ejecutar(contexto: ContextoHerramientas, argumentos: Any) -> ResultadoHerramienta:
    args = cast(ArgsNotas, argumentos)
    servicio = contexto.servicio_notas_listas
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "notas_no_disponibles", "Las Notas no están disponibles en esta sesión"
        )
    try:
        if args.accion == "crear":
            assert args.contenido is not None
            nota = await servicio.crear_nota(args.contenido)
            mensaje = "Note saved." if contexto.idioma == "en" else "Nota guardada."
            return ResultadoHerramienta.exito(
                {
                    "accion": "crear",
                    "estado": "guardada",
                    "nota": _nota_a_dict(nota),
                    "mensaje": mensaje,
                }
            )
        if args.accion == "listar":
            notas = await servicio.listar_notas()
            mensaje = "Notes listed." if contexto.idioma == "en" else "Estas son tus Notas."
            return ResultadoHerramienta.exito(
                {
                    "accion": "listar",
                    "notas": [_nota_a_dict(nota) for nota in notas],
                    "total": len(notas),
                    "mensaje": mensaje,
                }
            )
        if args.accion == "buscar":
            assert args.consulta is not None
            notas = await servicio.buscar_notas(args.consulta)
            mensaje = (
                "Notes found." if contexto.idioma == "en" else "Estas son las Notas encontradas."
            )
            return ResultadoHerramienta.exito(
                {
                    "accion": "buscar",
                    "consulta": args.consulta,
                    "notas": [_nota_a_dict(nota) for nota in notas],
                    "total": len(notas),
                    "mensaje": mensaje,
                }
            )
        texto = args.contenido or args.consulta
        nota = await servicio.borrar_nota(nota_id=args.nota_id, texto=texto)
        mensaje = "Note deleted." if contexto.idioma == "en" else "Nota borrada."
        return ResultadoHerramienta.exito(
            {
                "accion": "borrar",
                "estado": "borrada",
                "nota": _nota_a_dict(nota),
                "mensaje": mensaje,
            }
        )
    except NotaNoEncontrada:
        return ResultadoHerramienta.fallo(
            "nota_no_encontrada", "No se encontró esa Nota en el Perfil"
        )
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="notas",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo("notas_no_disponibles", "No se pudieron usar las Notas")


HERRAMIENTA_NOTAS = Herramienta(
    nombre="notas",
    descripcion=(
        "Gestiona las Notas del Usuario. Parámetros: accion ('crear', 'listar', 'buscar' o "
        "'borrar'); contenido (texto de la Nota al crear o borrar); consulta (texto a buscar); "
        "nota_id (UUID opcional para borrar una Nota concreta)."
    ),
    modelo_argumentos=ArgsNotas,
    ejecutar=_ejecutar,
)
