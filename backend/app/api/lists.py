import uuid

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.api.deps import PerfilIdDep, SessionDep
from app.api.profile import obtener_o_crear_perfil
from app.domain.notas_listas import (
    ElementoNoEncontrado,
    ListaDuplicada,
    ListaNoEncontrada,
)
from app.errors import ApiError
from app.models import ElementoLista, Lista
from app.schemas import ElementoListaOut, ListaOut
from app.services.notas_listas import (
    actualizar_elemento,
    actualizar_lista,
    borrar_elemento,
    borrar_lista,
    crear_elemento,
    crear_lista,
    listar_elementos,
    listar_listas,
    obtener_elemento,
    obtener_lista,
)

router = APIRouter(tags=["listas"])


class ListaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=1, max_length=120)

    @field_validator("nombre")
    @classmethod
    def _no_vacio(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El nombre no puede estar vacío")
        return value


class ElementoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: str = Field(min_length=1, max_length=1000)

    @field_validator("texto")
    @classmethod
    def _no_vacio(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El texto no puede estar vacío")
        return value


class ElementoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    texto: str | None = Field(default=None, max_length=1000)
    hecho: bool | None = None

    @field_validator("texto")
    @classmethod
    def _texto_valido(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not value.strip():
            raise ValueError("El texto no puede estar vacío")
        return value

    @model_validator(mode="after")
    def _al_menos_un_cambio(self) -> "ElementoUpdate":
        if self.texto is None and self.hecho is None:
            raise ValueError("Indica texto o hecho")
        return self


def _error_lista_no_encontrada() -> ApiError:
    return ApiError(404, "lista_no_encontrada", "La Lista no existe en tu Perfil")


def _error_lista_duplicada() -> ApiError:
    return ApiError(409, "lista_duplicada", "Ya existe una Lista con ese nombre en tu Perfil")


def _error_elemento_no_encontrado() -> ApiError:
    return ApiError(404, "elemento_no_encontrado", "El elemento no existe en la Lista")


def _lista_out(lista: Lista, elementos: list[ElementoLista]) -> ListaOut:
    return ListaOut(
        id=lista.id,
        perfil_id=lista.perfil_id,
        nombre=lista.nombre,
        creada_en=lista.creada_en,
        elementos=[ElementoListaOut.model_validate(elemento) for elemento in elementos],
    )


async def _lista_del_perfil(
    session: SessionDep, lista_id: uuid.UUID, perfil_id: uuid.UUID
) -> Lista:
    try:
        return await obtener_lista(session, lista_id, perfil_id)
    except ListaNoEncontrada as exc:
        raise _error_lista_no_encontrada() from exc


async def _elemento_de_lista(
    session: SessionDep, lista_id: uuid.UUID, elemento_id: uuid.UUID
) -> ElementoLista:
    try:
        return await obtener_elemento(session, lista_id, elemento_id)
    except ElementoNoEncontrado as exc:
        raise _error_elemento_no_encontrado() from exc


@router.get("/lists", response_model=list[ListaOut])
async def list_lists(perfil_id: PerfilIdDep, session: SessionDep) -> list[ListaOut]:
    listas = await listar_listas(session, perfil_id)
    return [_lista_out(lista, elementos) for lista, elementos in listas]


@router.post("/lists", response_model=ListaOut, status_code=201)
async def create_list(body: ListaRequest, perfil_id: PerfilIdDep, session: SessionDep) -> ListaOut:
    await obtener_o_crear_perfil(session, perfil_id)
    try:
        lista = await crear_lista(session, perfil_id, body.nombre)
    except ListaDuplicada as exc:
        raise _error_lista_duplicada() from exc
    return _lista_out(lista, [])


@router.get("/lists/{lista_id}", response_model=ListaOut)
async def get_list(lista_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep) -> ListaOut:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    elementos = await listar_elementos(session, lista.id)
    return _lista_out(lista, elementos)


@router.patch("/lists/{lista_id}", response_model=ListaOut)
async def update_list(
    lista_id: uuid.UUID,
    body: ListaRequest,
    perfil_id: PerfilIdDep,
    session: SessionDep,
) -> ListaOut:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    try:
        lista = await actualizar_lista(session, lista, body.nombre)
    except ListaDuplicada as exc:
        raise _error_lista_duplicada() from exc
    elementos = await listar_elementos(session, lista.id)
    return _lista_out(lista, elementos)


@router.delete("/lists/{lista_id}", status_code=204)
async def delete_list(lista_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep) -> Response:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    await borrar_lista(session, lista)
    return Response(status_code=204)


@router.post("/lists/{lista_id}/items", response_model=ElementoListaOut, status_code=201)
async def add_list_item(
    lista_id: uuid.UUID,
    body: ElementoCreate,
    perfil_id: PerfilIdDep,
    session: SessionDep,
) -> ElementoLista:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    return await crear_elemento(session, lista.id, body.texto)


@router.get("/lists/{lista_id}/items/{item_id}", response_model=ElementoListaOut)
async def get_list_item(
    lista_id: uuid.UUID,
    item_id: uuid.UUID,
    perfil_id: PerfilIdDep,
    session: SessionDep,
) -> ElementoLista:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    return await _elemento_de_lista(session, lista.id, item_id)


@router.patch("/lists/{lista_id}/items/{item_id}", response_model=ElementoListaOut)
async def update_list_item(
    lista_id: uuid.UUID,
    item_id: uuid.UUID,
    body: ElementoUpdate,
    perfil_id: PerfilIdDep,
    session: SessionDep,
) -> ElementoLista:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    elemento = await _elemento_de_lista(session, lista.id, item_id)
    return await actualizar_elemento(session, elemento, texto=body.texto, hecho=body.hecho)


@router.delete("/lists/{lista_id}/items/{item_id}", status_code=204)
async def delete_list_item(
    lista_id: uuid.UUID,
    item_id: uuid.UUID,
    perfil_id: PerfilIdDep,
    session: SessionDep,
) -> Response:
    lista = await _lista_del_perfil(session, lista_id, perfil_id)
    elemento = await _elemento_de_lista(session, lista.id, item_id)
    await borrar_elemento(session, elemento)
    return Response(status_code=204)
