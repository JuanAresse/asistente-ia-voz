"""Servicio de Avisos: persistencia por Perfil, reclamación atómica, hub y planificador."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.domain.avisos import (
    AvisoNoCancelable,
    AvisoNoEncontrado,
    asegurar_utc,
    formatear_anuncio_aviso,
    limpiar_texto,
)
from app.logging import LOGGER_NAME
from app.models import Aviso
from app.providers.runtime import ProveedorResuelto, sintetizar

logger = logging.getLogger(LOGGER_NAME)

Emitir = Callable[[dict[str, object]], Awaitable[None]]


async def crear_aviso(
    session: AsyncSession,
    perfil_id: uuid.UUID,
    *,
    tipo: str,
    texto: str,
    due_at: datetime,
    creado_en: datetime | None = None,
) -> Aviso:
    limpio = limpiar_texto(texto)
    if not limpio:
        raise ValueError("El texto del Aviso no puede estar vacío")
    momento = asegurar_utc(creado_en) if creado_en is not None else datetime.now(UTC)
    aviso = Aviso(
        id=uuid.uuid4(),
        perfil_id=perfil_id,
        tipo=tipo,
        texto=limpio,
        due_at=asegurar_utc(due_at),
        estado="pendiente",
        entregado_en=None,
        creado_en=momento,
    )
    session.add(aviso)
    await session.commit()
    return aviso


async def listar_avisos(
    session: AsyncSession,
    perfil_id: uuid.UUID,
    *,
    tipo: str | None = None,
    estado: str | None = None,
) -> list[Aviso]:
    consulta = select(Aviso).where(Aviso.perfil_id == perfil_id)
    if tipo is not None:
        consulta = consulta.where(Aviso.tipo == tipo)
    if estado is not None:
        consulta = consulta.where(Aviso.estado == estado)
    orden_estado = case(
        (Aviso.estado == "pendiente", 0),
        (Aviso.estado == "entregado", 1),
        else_=2,
    )
    resultado = await session.execute(
        consulta.order_by(orden_estado.asc(), Aviso.due_at.asc(), Aviso.id.asc())
    )
    return list(resultado.scalars().all())


async def obtener_aviso(session: AsyncSession, aviso_id: uuid.UUID, perfil_id: uuid.UUID) -> Aviso:
    aviso = await session.get(Aviso, aviso_id)
    if aviso is None or aviso.perfil_id != perfil_id:
        raise AvisoNoEncontrado
    return aviso


async def cancelar_aviso(session: AsyncSession, aviso: Aviso) -> Aviso:
    if aviso.estado != "pendiente":
        raise AvisoNoCancelable
    aviso.estado = "cancelado"
    await session.commit()
    return aviso


async def reclamar_vencidos(
    session: AsyncSession,
    *,
    perfiles: Iterable[uuid.UUID],
    ahora: datetime | None = None,
) -> list[Aviso]:
    """Reclama de forma atómica los Avisos vencidos de los Perfiles indicados.

    La actualización condicionada a `estado = 'pendiente'` garantiza que cada Aviso se
    entregue una sola vez aunque coincidan el planificador y una reconexión.
    """
    ids = list(dict.fromkeys(perfiles))
    if not ids:
        return []
    momento = asegurar_utc(ahora) if ahora is not None else datetime.now(UTC)
    seleccion = (
        select(Aviso.id)
        .where(
            Aviso.estado == "pendiente",
            Aviso.due_at <= momento,
            Aviso.perfil_id.in_(ids),
        )
        .with_for_update(skip_locked=True)
    )
    sentencia = (
        update(Aviso)
        .where(Aviso.id.in_(seleccion))
        .values(estado="entregado", entregado_en=momento)
        .returning(Aviso)
        .execution_options(synchronize_session=False)
    )
    resultado = await session.execute(sentencia)
    avisos = list(resultado.scalars().all())
    await session.commit()
    return avisos


@dataclass(eq=False)
class ConexionAvisos:
    """Conexión WebSocket activa apta para recibir Avisos de su Perfil."""

    perfil_id: uuid.UUID
    idioma: str
    proveedor: ProveedorResuelto
    emitir: Emitir


class HubAvisos:
    """Registro en memoria de conexiones activas por Perfil (un solo proceso)."""

    def __init__(self) -> None:
        self._conexiones: dict[uuid.UUID, list[ConexionAvisos]] = {}

    def registrar(self, conexion: ConexionAvisos) -> None:
        self._conexiones.setdefault(conexion.perfil_id, []).append(conexion)

    def desregistrar(self, conexion: ConexionAvisos) -> None:
        lista = self._conexiones.get(conexion.perfil_id)
        if not lista:
            return
        try:
            lista.remove(conexion)
        except ValueError:
            return
        if not lista:
            self._conexiones.pop(conexion.perfil_id, None)

    def perfiles_activos(self) -> set[uuid.UUID]:
        return set(self._conexiones)

    def conexiones(self, perfil_id: uuid.UUID) -> list[ConexionAvisos]:
        return list(self._conexiones.get(perfil_id, []))


def _iso(momento: datetime | None) -> str | None:
    if momento is None:
        return None
    return asegurar_utc(momento).isoformat()


async def construir_evento_aviso(
    aviso: Aviso,
    *,
    conexion: ConexionAvisos,
    timeout_seconds: float,
) -> dict[str, object]:
    """Construye `aviso.due`; sintetiza el anuncio con la Clave de la conexión si es posible."""
    evento: dict[str, object] = {
        "type": "aviso.due",
        "aviso_id": str(aviso.id),
        "tipo": aviso.tipo,
        "texto": aviso.texto,
        "due_at": _iso(aviso.due_at),
        "estado": aviso.estado,
        "entregado_en": _iso(aviso.entregado_en),
    }
    if not conexion.proveedor.capacidades.tts:
        return evento
    anuncio = formatear_anuncio_aviso(aviso.tipo, aviso.texto, conexion.idioma)
    try:
        audio = await sintetizar(
            conexion.proveedor,
            texto=anuncio,
            idioma=conexion.idioma,
            timeout_seconds=timeout_seconds,
        )
    except Exception as exc:
        logger.warning(
            json.dumps(
                {
                    "event": "aviso_tts_failed",
                    "aviso_id": str(aviso.id),
                    "error_type": type(exc).__name__,
                }
            )
        )
        return evento
    if audio:
        evento["audio_b64"] = base64.b64encode(audio).decode("ascii")
        evento["mime"] = "audio/wav"
    return evento


async def entregar_avisos_vencidos(
    *,
    sessionmaker: async_sessionmaker[AsyncSession],
    hub: HubAvisos,
    perfil_ids: Iterable[uuid.UUID] | None = None,
    ahora: datetime | None = None,
    timeout_seconds: float = 20.0,
) -> list[Aviso]:
    """Reclama y emite los Avisos vencidos de Perfiles con conexión activa."""
    activos = hub.perfiles_activos()
    objetivos = activos if perfil_ids is None else activos.intersection(perfil_ids)
    if not objetivos:
        return []
    async with sessionmaker() as session:
        avisos = await reclamar_vencidos(session, perfiles=objetivos, ahora=ahora)
    for aviso in avisos:
        for conexion in hub.conexiones(aviso.perfil_id):
            evento = await construir_evento_aviso(
                aviso, conexion=conexion, timeout_seconds=timeout_seconds
            )
            try:
                await conexion.emitir(evento)
            except Exception as exc:
                logger.warning(
                    json.dumps(
                        {
                            "event": "aviso_emit_failed",
                            "aviso_id": str(aviso.id),
                            "error_type": type(exc).__name__,
                        }
                    )
                )
    return avisos


class PlanificadorAvisos:
    """Bucle en segundo plano que entrega Avisos vencidos mientras la app está abierta."""

    def __init__(
        self,
        *,
        sessionmaker: async_sessionmaker[AsyncSession],
        hub: HubAvisos,
        intervalo: float,
        timeout_seconds: float,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._hub = hub
        self._intervalo = intervalo
        self._timeout_seconds = timeout_seconds
        self._tarea: asyncio.Task[None] | None = None

    async def iniciar(self) -> None:
        if self._tarea is not None:
            return
        self._tarea = asyncio.create_task(self._bucle())

    async def detener(self) -> None:
        tarea = self._tarea
        self._tarea = None
        if tarea is None:
            return
        tarea.cancel()
        await asyncio.gather(tarea, return_exceptions=True)

    async def _bucle(self) -> None:
        while True:
            try:
                await entregar_avisos_vencidos(
                    sessionmaker=self._sessionmaker,
                    hub=self._hub,
                    timeout_seconds=self._timeout_seconds,
                )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning(
                    json.dumps(
                        {
                            "event": "avisos_scheduler_failed",
                            "error_type": type(exc).__name__,
                        }
                    )
                )
            await asyncio.sleep(self._intervalo)


class ServicioAvisos:
    """Fachada de Herramientas: abre una sesión por operación filtrada por Perfil."""

    def __init__(
        self,
        *,
        sessionmaker: async_sessionmaker[AsyncSession],
        perfil_id: uuid.UUID,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._perfil_id = perfil_id

    async def crear_aviso(self, *, tipo: str, texto: str, due_at: datetime) -> Aviso:
        async with self._sessionmaker() as session:
            return await crear_aviso(
                session, self._perfil_id, tipo=tipo, texto=texto, due_at=due_at
            )

    async def listar_avisos(
        self, *, tipo: str | None = None, estado: str | None = None
    ) -> list[Aviso]:
        async with self._sessionmaker() as session:
            return await listar_avisos(session, self._perfil_id, tipo=tipo, estado=estado)

    async def cancelar_aviso(self, aviso_id: uuid.UUID) -> Aviso:
        async with self._sessionmaker() as session:
            aviso = await obtener_aviso(session, aviso_id, self._perfil_id)
            return await cancelar_aviso(session, aviso)
