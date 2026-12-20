import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import PerfilIdDep, SessionDep
from app.models import (
    Aviso,
    Conversacion,
    ElementoLista,
    Lista,
    Nota,
    Perfil,
    Recuerdo,
    Turno,
)
from app.schemas import (
    AvisoOut,
    ConversacionDetalleOut,
    ElementoListaOut,
    ExportacionPerfilOut,
    ListaOut,
    NotaOut,
    PerfilOut,
    PerfilUpdate,
    RecuerdoOut,
    TurnoOut,
)
from app.services.avisos import listar_avisos
from app.services.notas_listas import listar_listas, listar_notas

router = APIRouter(tags=["perfil"])


async def obtener_o_crear_perfil(session: AsyncSession, perfil_id: uuid.UUID) -> Perfil:
    """Devuelve el Perfil, creándolo de forma perezosa en su primer contacto."""
    perfil = await session.get(Perfil, perfil_id)
    if perfil is None:
        statement = (
            insert(Perfil).values(id=perfil_id).on_conflict_do_nothing(index_elements=[Perfil.id])
        )
        await session.execute(statement)
        await session.commit()
        perfil = await session.get(Perfil, perfil_id)
    if perfil is None:
        raise RuntimeError("No se pudo crear el Perfil")
    return perfil


@router.get("/profile", response_model=PerfilOut)
async def get_or_create_profile(perfil_id: PerfilIdDep, session: SessionDep) -> Perfil:
    return await obtener_o_crear_perfil(session, perfil_id)


@router.patch("/profile", response_model=PerfilOut)
async def update_profile(
    cambios: PerfilUpdate, perfil_id: PerfilIdDep, session: SessionDep
) -> Perfil:
    """Actualiza el idioma de conversación persistido en el Perfil."""
    perfil = await obtener_o_crear_perfil(session, perfil_id)
    perfil.idioma_preferido = cambios.idioma_preferido
    await session.commit()
    await session.refresh(perfil)
    return perfil


@router.get("/profile/export", response_model=ExportacionPerfilOut)
async def export_profile(perfil_id: PerfilIdDep, session: SessionDep) -> ExportacionPerfilOut:
    perfil = await obtener_o_crear_perfil(session, perfil_id)
    resultado_conversaciones = await session.execute(
        select(Conversacion)
        .where(Conversacion.perfil_id == perfil_id)
        .order_by(Conversacion.actualizada_en.desc(), Conversacion.creada_en.desc())
    )
    conversaciones = list(resultado_conversaciones.scalars().all())

    turnos_por_conversacion: dict[uuid.UUID, list[TurnoOut]] = {
        conversacion.id: [] for conversacion in conversaciones
    }
    if conversaciones:
        resultado_turnos = await session.execute(
            select(Turno)
            .where(Turno.conversacion_id.in_(list(turnos_por_conversacion)))
            .order_by(Turno.conversacion_id.asc(), Turno.orden.asc())
        )
        for turno in resultado_turnos.scalars().all():
            turnos_por_conversacion[turno.conversacion_id].append(TurnoOut.model_validate(turno))

    resultado_recuerdos = await session.execute(
        select(Recuerdo)
        .where(Recuerdo.perfil_id == perfil_id)
        .order_by(Recuerdo.actualizado_en.desc(), Recuerdo.creado_en.desc())
    )
    recuerdos = list(resultado_recuerdos.scalars().all())

    notas = await listar_notas(session, perfil_id)
    listas = await listar_listas(session, perfil_id)
    avisos = await listar_avisos(session, perfil_id)

    return ExportacionPerfilOut(
        perfil=PerfilOut.model_validate(perfil),
        exportado_en=datetime.now(UTC),
        conversaciones=[
            ConversacionDetalleOut(
                id=conversacion.id,
                titulo=conversacion.titulo,
                idioma=conversacion.idioma,
                creada_en=conversacion.creada_en,
                actualizada_en=conversacion.actualizada_en,
                turnos=turnos_por_conversacion[conversacion.id],
            )
            for conversacion in conversaciones
        ],
        recuerdos=[RecuerdoOut.model_validate(recuerdo) for recuerdo in recuerdos],
        notas=[NotaOut.model_validate(nota) for nota in notas],
        listas=[
            ListaOut(
                id=lista.id,
                perfil_id=lista.perfil_id,
                nombre=lista.nombre,
                creada_en=lista.creada_en,
                elementos=[ElementoListaOut.model_validate(elemento) for elemento in elementos],
            )
            for lista, elementos in listas
        ],
        avisos=[AvisoOut.model_validate(aviso) for aviso in avisos],
    )


@router.delete("/profile/memory", status_code=204)
async def delete_profile_memory(perfil_id: PerfilIdDep, session: SessionDep) -> Response:
    """Borra la Memoria del Perfil (Conversaciones, Recuerdos, Notas, Listas y Avisos)."""
    await session.execute(
        delete(ElementoLista).where(
            ElementoLista.lista_id.in_(select(Lista.id).where(Lista.perfil_id == perfil_id))
        )
    )
    await session.execute(delete(Lista).where(Lista.perfil_id == perfil_id))
    await session.execute(delete(Nota).where(Nota.perfil_id == perfil_id))
    await session.execute(delete(Aviso).where(Aviso.perfil_id == perfil_id))
    await session.execute(delete(Recuerdo).where(Recuerdo.perfil_id == perfil_id))
    await session.execute(delete(Conversacion).where(Conversacion.perfil_id == perfil_id))
    await session.commit()
    return Response(status_code=204)
