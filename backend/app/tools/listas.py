"""Herramienta `listas`: crear, borrar y listar Listas y gestionar sus elementos."""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal, cast

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator, model_validator

from app.domain.notas_listas import (
    ElementoNoEncontrado,
    ListaDuplicada,
    ListaNoEncontrada,
)
from app.logging import log_event
from app.models import ElementoLista, Lista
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


class ArgsListas(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    accion: Literal[
        "crear",
        "borrar",
        "listar",
        "listar_elementos",
        "anadir",
        "quitar",
        "marcar",
        "desmarcar",
    ]
    nombre: str | None = Field(default=None, max_length=120)
    lista_id: UuidTexto | None = None
    texto: str | None = Field(default=None, max_length=1000)
    item_id: UuidTexto | None = None

    @field_validator("nombre", "texto")
    @classmethod
    def _no_vacio(cls, value: str | None) -> str | None:
        if value is None:
            return None
        limpio = value.strip()
        if not limpio:
            raise ValueError("El texto no puede estar vacío")
        return limpio

    @model_validator(mode="after")
    def _coherente(self) -> ArgsListas:
        tiene_lista = self.nombre is not None or self.lista_id is not None
        if self.accion == "crear":
            if self.nombre is None:
                raise ValueError("Para crear una Lista hace falta nombre")
            if self.lista_id is not None or self.texto is not None or self.item_id is not None:
                raise ValueError("Crear una Lista solo acepta nombre")
        elif self.accion == "listar":
            if any(
                valor is not None
                for valor in (self.nombre, self.lista_id, self.texto, self.item_id)
            ):
                raise ValueError("Listar no acepta nombre, lista_id, texto ni item_id")
        elif self.accion in ("borrar", "listar_elementos"):
            if not tiene_lista:
                raise ValueError("Indica nombre o lista_id")
            if self.texto is not None or self.item_id is not None:
                raise ValueError("Esta acción solo acepta nombre o lista_id")
        elif self.accion == "anadir":
            if not tiene_lista or self.texto is None:
                raise ValueError("Para añadir un elemento indica nombre o lista_id y texto")
            if self.item_id is not None:
                raise ValueError("Añadir no acepta item_id")
        elif not tiene_lista or (self.texto is None and self.item_id is None):
            raise ValueError("Para gestionar un elemento indica lista y texto o item_id")
        return self


def _elemento_a_dict(elemento: ElementoLista) -> dict[str, Any]:
    return {
        "id": str(elemento.id),
        "texto": elemento.texto,
        "hecho": elemento.hecho,
        "posicion": elemento.posicion,
    }


def _lista_a_dict(lista: Lista, elementos: list[ElementoLista]) -> dict[str, Any]:
    return {
        "id": str(lista.id),
        "nombre": lista.nombre,
        "elementos": [_elemento_a_dict(elemento) for elemento in elementos],
    }


async def _ejecutar(contexto: ContextoHerramientas, argumentos: Any) -> ResultadoHerramienta:
    args = cast(ArgsListas, argumentos)
    servicio = contexto.servicio_notas_listas
    if servicio is None or contexto.perfil_id is None:
        return ResultadoHerramienta.fallo(
            "listas_no_disponibles", "Las Listas no están disponibles en esta sesión"
        )
    try:
        if args.accion == "crear":
            assert args.nombre is not None
            lista = await servicio.crear_lista(args.nombre)
            mensaje = "List created." if contexto.idioma == "en" else "Lista creada."
            return ResultadoHerramienta.exito(
                {
                    "accion": "crear",
                    "estado": "creada",
                    "lista": _lista_a_dict(lista, []),
                    "mensaje": mensaje,
                }
            )
        if args.accion == "listar":
            listas = await servicio.listar_listas()
            mensaje = "Lists listed." if contexto.idioma == "en" else "Estas son tus Listas."
            return ResultadoHerramienta.exito(
                {
                    "accion": "listar",
                    "listas": [_lista_a_dict(lista, elementos) for lista, elementos in listas],
                    "total": len(listas),
                    "mensaje": mensaje,
                }
            )
        if args.accion == "borrar":
            lista = await servicio.borrar_lista(lista_id=args.lista_id, nombre=args.nombre)
            mensaje = "List deleted." if contexto.idioma == "en" else "Lista borrada."
            return ResultadoHerramienta.exito(
                {
                    "accion": "borrar",
                    "estado": "borrada",
                    "lista": {"id": str(lista.id), "nombre": lista.nombre},
                    "mensaje": mensaje,
                }
            )
        if args.accion == "listar_elementos":
            lista, elementos = await servicio.listar_elementos(
                lista_id=args.lista_id, nombre=args.nombre
            )
            mensaje = (
                "List items listed."
                if contexto.idioma == "en"
                else "Estos son los elementos de la Lista."
            )
            return ResultadoHerramienta.exito(
                {
                    "accion": "listar_elementos",
                    "lista": {"id": str(lista.id), "nombre": lista.nombre},
                    "elementos": [_elemento_a_dict(elemento) for elemento in elementos],
                    "total": len(elementos),
                    "mensaje": mensaje,
                }
            )
        if args.accion == "anadir":
            assert args.texto is not None
            lista, elemento = await servicio.anadir_elemento(
                lista_id=args.lista_id, nombre=args.nombre, texto=args.texto
            )
            mensaje = "Item added." if contexto.idioma == "en" else "Elemento añadido."
            return ResultadoHerramienta.exito(
                {
                    "accion": "anadir",
                    "estado": "anadido",
                    "lista": {"id": str(lista.id), "nombre": lista.nombre},
                    "elemento": _elemento_a_dict(elemento),
                    "mensaje": mensaje,
                }
            )
        if args.accion == "quitar":
            lista, elemento = await servicio.quitar_elemento(
                lista_id=args.lista_id,
                nombre=args.nombre,
                elemento_id=args.item_id,
                texto=args.texto,
            )
            mensaje = "Item removed." if contexto.idioma == "en" else "Elemento quitado."
            return ResultadoHerramienta.exito(
                {
                    "accion": "quitar",
                    "estado": "quitado",
                    "lista": {"id": str(lista.id), "nombre": lista.nombre},
                    "elemento": _elemento_a_dict(elemento),
                    "mensaje": mensaje,
                }
            )
        hecho = args.accion == "marcar"
        lista, elemento = await servicio.marcar_elemento(
            hecho=hecho,
            lista_id=args.lista_id,
            nombre=args.nombre,
            elemento_id=args.item_id,
            texto=args.texto,
        )
        if contexto.idioma == "en":
            mensaje = "Item marked as done." if hecho else "Item marked as pending."
        else:
            mensaje = "Elemento marcado como hecho." if hecho else "Elemento desmarcado."
        return ResultadoHerramienta.exito(
            {
                "accion": args.accion,
                "estado": "marcado" if hecho else "desmarcado",
                "lista": {"id": str(lista.id), "nombre": lista.nombre},
                "elemento": _elemento_a_dict(elemento),
                "mensaje": mensaje,
            }
        )
    except ListaNoEncontrada:
        return ResultadoHerramienta.fallo(
            "lista_no_encontrada", "No se encontró esa Lista en el Perfil"
        )
    except ListaDuplicada:
        return ResultadoHerramienta.fallo(
            "lista_duplicada", "Ya existe una Lista con ese nombre en el Perfil"
        )
    except ElementoNoEncontrado:
        return ResultadoHerramienta.fallo(
            "elemento_no_encontrado", "No se encontró ese elemento en la Lista"
        )
    except Exception as exc:
        log_event(
            "tool_unexpected_error",
            level="warning",
            tool="listas",
            error_type=type(exc).__name__,
        )
        return ResultadoHerramienta.fallo("listas_no_disponibles", "No se pudieron usar las Listas")


HERRAMIENTA_LISTAS = Herramienta(
    nombre="listas",
    descripcion=(
        "Gestiona las Listas del Usuario (por ejemplo la lista de la compra). Parámetros: "
        "accion ('crear', 'borrar', 'listar', 'listar_elementos', 'anadir', 'quitar', "
        "'marcar' o 'desmarcar'); nombre o lista_id para identificar la Lista; texto para "
        "añadir, quitar, marcar o desmarcar un elemento; item_id opcional para operar sobre "
        "un elemento concreto."
    ),
    modelo_argumentos=ArgsListas,
    ejecutar=_ejecutar,
)
