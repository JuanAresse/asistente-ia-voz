"""Orquestación de Turnos: STT → LLM en streaming → TTS por frases, con persistencia."""

import asyncio
import base64
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.logging import LOGGER_NAME
from app.models import Conversacion, Turno
from app.providers.openai_provider import ProveedorError
from app.providers.runtime import (
    ProveedorResuelto,
    completar_chat,
    sintetizar,
    stream_chat,
    transcribir,
)

logger = logging.getLogger(LOGGER_NAME)

Emitir = Callable[[dict[str, object]], Awaitable[None]]

MAX_LONGITUD_FRASE = 140
FIN_DE_FRASE = frozenset(".!?…\n")
VENTANA_TURNOS = 12
TITULO_POR_DEFECTO = {"es": "Nueva conversación", "en": "New conversation"}


class TroceadorFrases:
    """Acumula texto en streaming y lo corta en frases para sintetizar voz cuanto antes."""

    def __init__(self, max_longitud: int = MAX_LONGITUD_FRASE) -> None:
        self._buffer = ""
        self._max_longitud = max_longitud

    def _extraer(self) -> str | None:
        if not self._buffer:
            return None
        for indice, caracter in enumerate(self._buffer):
            if caracter in FIN_DE_FRASE and (
                indice + 1 == len(self._buffer) or self._buffer[indice + 1].isspace()
            ):
                return self._buffer[: indice + 1]
        if len(self._buffer) >= self._max_longitud:
            corte = self._buffer.rfind(" ", 0, self._max_longitud)
            if corte <= 0:
                corte = self._max_longitud
            return self._buffer[:corte]
        return None

    def agregar(self, texto: str) -> list[str]:
        self._buffer += texto
        frases: list[str] = []
        while True:
            frase = self._extraer()
            if frase is None:
                break
            self._buffer = self._buffer[len(frase) :].lstrip()
            limpia = frase.strip()
            if limpia:
                frases.append(limpia)
        return frases

    def vaciar(self) -> str | None:
        resto = self._buffer.strip()
        self._buffer = ""
        return resto or None


def _zona(zona_horaria: str) -> tzinfo:
    try:
        return ZoneInfo(zona_horaria)
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def construir_system_prompt(
    *, idioma: str, zona_horaria: str, ahora: datetime | None = None
) -> str:
    momento = (ahora or datetime.now(UTC)).astimezone(_zona(zona_horaria))
    fecha = momento.strftime("%Y-%m-%d %H:%M")
    if idioma == "en":
        return (
            "You are Vox, a friendly voice assistant. Reply in English, briefly and naturally, "
            "as in a spoken conversation, without markdown or long lists. "
            f"The user's current local date and time is {fecha} ({zona_horaria})."
        )
    return (
        "Eres Vox, un asistente de voz cercano y claro. Responde en español, de forma breve y "
        "natural, como en una conversación hablada, sin markdown ni listas largas. "
        f"La fecha y hora local actual del Usuario es {fecha} ({zona_horaria})."
    )


def _evento_audio(turno_id: uuid.UUID, secuencia: int, audio: bytes) -> dict[str, object]:
    return {
        "type": "assistant.audio",
        "turno_id": str(turno_id),
        "seq": secuencia,
        "mime": "audio/wav",
        "audio_b64": base64.b64encode(audio).decode("ascii"),
    }


class SesionConversacion:
    """Estado en memoria de una conexión de conversación y procesamiento de sus Turnos."""

    def __init__(
        self,
        *,
        sessionmaker: async_sessionmaker[AsyncSession],
        perfil_id: uuid.UUID,
        idioma: str,
        zona_horaria: str,
        proveedor: ProveedorResuelto,
        conversacion_id: uuid.UUID | None = None,
    ) -> None:
        self._sessionmaker = sessionmaker
        self.perfil_id = perfil_id
        self.idioma = idioma
        self.zona_horaria = zona_horaria
        self.proveedor = proveedor
        self.conversacion_id = conversacion_id

    async def conversacion_disponible(self, conversacion_id: uuid.UUID) -> bool:
        async with self._sessionmaker() as session:
            conversacion = await session.get(Conversacion, conversacion_id)
            return conversacion is not None and conversacion.perfil_id == self.perfil_id

    async def asegurar_conversacion(self) -> uuid.UUID:
        if self.conversacion_id is not None:
            return self.conversacion_id
        async with self._sessionmaker() as session:
            conversacion = Conversacion(
                id=uuid.uuid4(),
                perfil_id=self.perfil_id,
                titulo=TITULO_POR_DEFECTO.get(self.idioma, TITULO_POR_DEFECTO["es"]),
                idioma=self.idioma,
            )
            session.add(conversacion)
            await session.commit()
            self.conversacion_id = conversacion.id
            return conversacion.id

    async def _resumir(self, anterior: str | None, turnos: list[Turno]) -> str:
        lineas: list[str] = []
        for turno in turnos:
            if turno.texto_usuario:
                lineas.append(f"Usuario: {turno.texto_usuario}")
            if turno.texto_asistente:
                lineas.append(f"Vox: {turno.texto_asistente}")
        if self.idioma == "en":
            instruccion = (
                "Summarise the following conversation between the User and Vox in the third "
                "person, briefly (max 120 words), keeping relevant facts, names, decisions and "
                "open questions. If there is a previous summary, merge it with the new turns. "
                "Reply only with the summary."
            )
            etiqueta_previa, etiqueta_nueva = "Previous summary", "New turns"
        else:
            instruccion = (
                "Resume en tercera persona y de forma breve (máximo 120 palabras) la siguiente "
                "conversación entre el Usuario y Vox, conservando hechos, nombres, decisiones y "
                "preguntas abiertas relevantes. Si ya había un resumen, intégralo con los turnos "
                "nuevos. Responde solo con el resumen."
            )
            etiqueta_previa, etiqueta_nueva = "Resumen previo", "Turnos nuevos"
        partes: list[str] = []
        if anterior:
            partes.append(f"{etiqueta_previa}:\n{anterior}")
        partes.append(f"{etiqueta_nueva}:\n" + "\n".join(lineas))
        return await completar_chat(
            self.proveedor,
            [
                {"role": "system", "content": instruccion},
                {"role": "user", "content": "\n\n".join(partes)},
            ],
        )

    async def _resumen_actualizado(self, recientes: list[Turno]) -> str | None:
        """Genera o actualiza el resumen rodante de los Turnos fuera de la ventana reciente."""
        if self.conversacion_id is None or not recientes:
            return None
        corte = recientes[0].orden - 1
        if corte <= 0:
            return None
        async with self._sessionmaker() as session:
            conversacion = await session.get(Conversacion, self.conversacion_id)
        if conversacion is None:
            return None
        if (
            conversacion.resumen_hasta_orden is not None
            and conversacion.resumen_hasta_orden >= corte
        ):
            return conversacion.resumen
        desde = (conversacion.resumen_hasta_orden or 0) + 1
        async with self._sessionmaker() as session:
            resultado = await session.execute(
                select(Turno)
                .where(
                    Turno.conversacion_id == self.conversacion_id,
                    Turno.orden >= desde,
                    Turno.orden <= corte,
                )
                .order_by(Turno.orden.asc())
            )
            pendientes = list(resultado.scalars().all())
        if not pendientes:
            return conversacion.resumen
        try:
            resumen = await self._resumir(conversacion.resumen, pendientes)
        except ProveedorError:
            logger.warning("No se pudo actualizar el resumen rodante", exc_info=True)
            return conversacion.resumen
        if not resumen:
            return conversacion.resumen
        async with self._sessionmaker() as session:
            actual = await session.get(Conversacion, self.conversacion_id)
            if actual is not None:
                actual.resumen = resumen
                actual.resumen_hasta_orden = corte
                await session.commit()
        return resumen

    async def construir_mensajes(self, texto_usuario: str) -> list[dict[str, str]]:
        system = construir_system_prompt(idioma=self.idioma, zona_horaria=self.zona_horaria)
        recientes: list[Turno] = []
        resumen: str | None = None
        if self.conversacion_id is not None:
            async with self._sessionmaker() as session:
                total = await session.scalar(
                    select(func.count())
                    .select_from(Turno)
                    .where(Turno.conversacion_id == self.conversacion_id)
                )
                resultado = await session.execute(
                    select(Turno)
                    .where(Turno.conversacion_id == self.conversacion_id)
                    .order_by(Turno.orden.desc())
                    .limit(VENTANA_TURNOS)
                )
                recientes = list(reversed(resultado.scalars().all()))
            if (total or 0) > VENTANA_TURNOS:
                resumen = await self._resumen_actualizado(recientes)
        if resumen:
            etiqueta = (
                "Conversation summary so far"
                if self.idioma == "en"
                else "Resumen de la conversación hasta ahora"
            )
            system = f"{system}\n\n{etiqueta}:\n{resumen}"
        mensajes: list[dict[str, str]] = [{"role": "system", "content": system}]
        for turno in recientes:
            if turno.texto_usuario:
                mensajes.append({"role": "user", "content": turno.texto_usuario})
            if turno.texto_asistente:
                mensajes.append({"role": "assistant", "content": turno.texto_asistente})
        mensajes.append({"role": "user", "content": texto_usuario})
        return mensajes

    async def _persistir_turno(
        self,
        *,
        turno_id: uuid.UUID,
        texto_usuario: str,
        texto_asistente: str,
        estado: str,
    ) -> None:
        if self.conversacion_id is None:
            raise RuntimeError("No hay Conversación activa para persistir el Turno")
        async with self._sessionmaker() as session:
            conversacion = await session.get(Conversacion, self.conversacion_id)
            if conversacion is None:
                raise RuntimeError("La Conversación activa no existe")
            maximo = await session.scalar(
                select(func.coalesce(func.max(Turno.orden), 0)).where(
                    Turno.conversacion_id == self.conversacion_id
                )
            )
            orden = int(maximo or 0)
            turno = Turno(
                id=turno_id,
                conversacion_id=self.conversacion_id,
                orden=orden + 1,
                texto_usuario=texto_usuario,
                texto_asistente=texto_asistente,
                estado=estado,
                herramientas=[],
            )
            session.add(turno)
            if orden == 0 and texto_usuario.strip():
                conversacion.titulo = texto_usuario.strip()[:60]
            conversacion.actualizada_en = datetime.now(UTC)
            await session.commit()

    async def _persistir_fallido(
        self, turno_id: uuid.UUID, texto_usuario: str, texto_asistente: str
    ) -> None:
        await self._persistir_turno(
            turno_id=turno_id,
            texto_usuario=texto_usuario,
            texto_asistente=texto_asistente,
            estado="fallido",
        )

    async def procesar_audio(
        self,
        *,
        turno_id: uuid.UUID,
        audio: bytes,
        mime: str,
        emitir: Emitir,
    ) -> None:
        texto_usuario = ""
        texto_asistente = ""
        secuencia = 0
        try:
            try:
                texto_usuario = await transcribir(
                    self.proveedor, audio=audio, mime=mime, idioma=self.idioma
                )
            except ProveedorError as exc:
                await self._persistir_fallido(turno_id, "", "")
                await emitir({"type": "turn.failed", "turno_id": str(turno_id), "code": exc.code})
                return
            if not texto_usuario:
                await self._persistir_fallido(turno_id, "", "")
                await emitir({"type": "turn.failed", "turno_id": str(turno_id), "code": "sin_voz"})
                return

            await emitir(
                {"type": "transcript.user", "turno_id": str(turno_id), "text": texto_usuario}
            )
            mensajes = await self.construir_mensajes(texto_usuario)
            troceador = TroceadorFrases()
            try:
                async for delta in stream_chat(self.proveedor, mensajes):
                    texto_asistente += delta
                    await emitir(
                        {"type": "assistant.delta", "turno_id": str(turno_id), "delta": delta}
                    )
                    for frase in troceador.agregar(delta):
                        audio_frase = await sintetizar(
                            self.proveedor, texto=frase, idioma=self.idioma
                        )
                        await emitir(_evento_audio(turno_id, secuencia, audio_frase))
                        secuencia += 1
                resto = troceador.vaciar()
                if resto is not None:
                    audio_resto = await sintetizar(self.proveedor, texto=resto, idioma=self.idioma)
                    await emitir(_evento_audio(turno_id, secuencia, audio_resto))
                    secuencia += 1
            except ProveedorError as exc:
                await self._persistir_fallido(turno_id, texto_usuario, texto_asistente)
                await emitir({"type": "turn.failed", "turno_id": str(turno_id), "code": exc.code})
                return

            await self._persistir_turno(
                turno_id=turno_id,
                texto_usuario=texto_usuario,
                texto_asistente=texto_asistente,
                estado="completado",
            )
            await emitir(
                {
                    "type": "assistant.done",
                    "turno_id": str(turno_id),
                    "text": texto_asistente,
                    "status": "completado",
                }
            )
        except asyncio.CancelledError:
            await self._persistir_turno(
                turno_id=turno_id,
                texto_usuario=texto_usuario,
                texto_asistente=texto_asistente,
                estado="interrumpido",
            )
            await emitir(
                {
                    "type": "assistant.done",
                    "turno_id": str(turno_id),
                    "text": texto_asistente,
                    "status": "interrumpido",
                }
            )
            raise
