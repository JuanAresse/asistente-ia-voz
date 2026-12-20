import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.deps import PerfilIdDep, SessionDep
from app.api.profile import obtener_o_crear_perfil
from app.domain.avisos import (
    AvisoNoCancelable,
    AvisoNoEncontrado,
    FechaPasada,
    asegurar_fecha_futura,
)
from app.errors import ApiError
from app.models import Aviso
from app.schemas import AvisoOut
from app.services.avisos import cancelar_aviso, crear_aviso, listar_avisos, obtener_aviso

router = APIRouter(tags=["avisos"])


class AvisoCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: Literal["temporizador", "recordatorio"]
    texto: str = Field(min_length=1, max_length=500)
    due_at: datetime

    @field_validator("texto")
    @classmethod
    def _no_vacio(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El texto no puede estar vacío")
        return value

    @field_validator("due_at")
    @classmethod
    def _con_zona(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("due_at debe incluir zona horaria")
        return value


def _error_no_encontrado() -> ApiError:
    return ApiError(404, "aviso_no_encontrado", "El Aviso no existe en tu Perfil")


def _error_no_cancelable() -> ApiError:
    return ApiError(409, "aviso_no_pendiente", "El Aviso ya no está pendiente")


@router.get("/avisos", response_model=list[AvisoOut])
async def list_notices(
    perfil_id: PerfilIdDep,
    session: SessionDep,
    tipo: Literal["temporizador", "recordatorio"] | None = Query(default=None),
    estado: Literal["pendiente", "entregado", "cancelado"] | None = Query(default=None),
) -> list[Aviso]:
    return await listar_avisos(session, perfil_id, tipo=tipo, estado=estado)


@router.post("/avisos", response_model=AvisoOut, status_code=201)
async def create_notice(body: AvisoCreate, perfil_id: PerfilIdDep, session: SessionDep) -> Aviso:
    await obtener_o_crear_perfil(session, perfil_id)
    try:
        asegurar_fecha_futura(body.due_at, datetime.now(UTC))
    except FechaPasada as exc:
        raise ApiError(400, "fecha_pasada", "La fecha del Aviso ya ha pasado") from exc
    return await crear_aviso(
        session,
        perfil_id,
        tipo=body.tipo,
        texto=body.texto,
        due_at=body.due_at,
    )


@router.delete("/avisos/{aviso_id}", response_model=AvisoOut)
async def cancel_notice(aviso_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep) -> Aviso:
    try:
        aviso = await obtener_aviso(session, aviso_id, perfil_id)
    except AvisoNoEncontrado as exc:
        raise _error_no_encontrado() from exc
    try:
        return await cancelar_aviso(session, aviso)
    except AvisoNoCancelable as exc:
        raise _error_no_cancelable() from exc
