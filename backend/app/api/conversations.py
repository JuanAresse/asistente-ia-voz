import uuid

from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import PerfilIdDep, SessionDep
from app.errors import ApiError
from app.models import Conversacion, Turno
from app.schemas import ConversacionDetalleOut, ConversacionResumenOut, TurnoOut

router = APIRouter(tags=["conversaciones"])


async def _conversacion_del_perfil(
    session: SessionDep, conversacion_id: uuid.UUID, perfil_id: uuid.UUID
) -> Conversacion:
    conversacion = await session.get(Conversacion, conversacion_id)
    if conversacion is None or conversacion.perfil_id != perfil_id:
        raise ApiError(404, "conversacion_no_encontrada", "La Conversación no existe en tu Perfil")
    return conversacion


@router.get("/conversations", response_model=list[ConversacionResumenOut])
async def list_conversations(perfil_id: PerfilIdDep, session: SessionDep) -> list[Conversacion]:
    resultado = await session.execute(
        select(Conversacion)
        .where(Conversacion.perfil_id == perfil_id)
        .order_by(Conversacion.actualizada_en.desc(), Conversacion.creada_en.desc())
    )
    return list(resultado.scalars().all())


@router.get("/conversations/{conversacion_id}", response_model=ConversacionDetalleOut)
async def get_conversation(
    conversacion_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep
) -> ConversacionDetalleOut:
    conversacion = await _conversacion_del_perfil(session, conversacion_id, perfil_id)
    resultado = await session.execute(
        select(Turno).where(Turno.conversacion_id == conversacion.id).order_by(Turno.orden.asc())
    )
    turnos = [TurnoOut.model_validate(turno) for turno in resultado.scalars().all()]
    return ConversacionDetalleOut(
        id=conversacion.id,
        titulo=conversacion.titulo,
        idioma=conversacion.idioma,
        creada_en=conversacion.creada_en,
        actualizada_en=conversacion.actualizada_en,
        turnos=turnos,
    )


@router.delete("/conversations/{conversacion_id}", status_code=204)
async def delete_conversation(
    conversacion_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep
) -> Response:
    conversacion = await _conversacion_del_perfil(session, conversacion_id, perfil_id)
    await session.delete(conversacion)
    await session.commit()
    return Response(status_code=204)
