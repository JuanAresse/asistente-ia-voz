import uuid

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.deps import PerfilIdDep, SessionDep
from app.api.profile import obtener_o_crear_perfil
from app.domain.notas_listas import NotaNoEncontrada
from app.errors import ApiError
from app.models import Nota
from app.schemas import NotaOut
from app.services.notas_listas import (
    actualizar_nota,
    borrar_nota,
    crear_nota,
    listar_notas,
    obtener_nota,
)

router = APIRouter(tags=["notas"])


class NotaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contenido: str = Field(min_length=1, max_length=2000)

    @field_validator("contenido")
    @classmethod
    def _no_vacio(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El contenido no puede estar vacío")
        return value


def _error_nota_no_encontrada() -> ApiError:
    return ApiError(404, "nota_no_encontrada", "La Nota no existe en tu Perfil")


async def _nota_del_perfil(session: SessionDep, nota_id: uuid.UUID, perfil_id: uuid.UUID) -> Nota:
    try:
        return await obtener_nota(session, nota_id, perfil_id)
    except NotaNoEncontrada as exc:
        raise _error_nota_no_encontrada() from exc


@router.get("/notes", response_model=list[NotaOut])
async def list_notes(perfil_id: PerfilIdDep, session: SessionDep) -> list[Nota]:
    return await listar_notas(session, perfil_id)


@router.post("/notes", response_model=NotaOut, status_code=201)
async def create_note(body: NotaRequest, perfil_id: PerfilIdDep, session: SessionDep) -> Nota:
    await obtener_o_crear_perfil(session, perfil_id)
    return await crear_nota(session, perfil_id, body.contenido)


@router.get("/notes/{nota_id}", response_model=NotaOut)
async def get_note(nota_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep) -> Nota:
    return await _nota_del_perfil(session, nota_id, perfil_id)


@router.patch("/notes/{nota_id}", response_model=NotaOut)
async def update_note(
    nota_id: uuid.UUID,
    body: NotaRequest,
    perfil_id: PerfilIdDep,
    session: SessionDep,
) -> Nota:
    nota = await _nota_del_perfil(session, nota_id, perfil_id)
    return await actualizar_nota(session, nota, body.contenido)


@router.delete("/notes/{nota_id}", status_code=204)
async def delete_note(nota_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep) -> Response:
    nota = await _nota_del_perfil(session, nota_id, perfil_id)
    await borrar_nota(session, nota)
    return Response(status_code=204)
