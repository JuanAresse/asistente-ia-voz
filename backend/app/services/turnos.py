"""Orquestación de Turnos: STT → LLM en streaming → TTS por frases, con persistencia."""

import asyncio
import base64
import contextlib
import json
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.logging import log_event
from app.models import Conversacion, Turno
from app.observability.metricas import EstadoTurno, MetricasTurno
from app.observability.trazas import (
    OPERACION_HERRAMIENTA,
    OPERACION_TURNO,
    SPAN_TURNO,
    TRAZAS_NOOP,
    SpanVox,
    Trazas,
    nombre_proveedor_genai,
)
from app.providers.openai_provider import ProveedorError
from app.providers.runtime import (
    DeltaTexto,
    LlamadaHerramienta,
    ProveedorResuelto,
    completar_chat,
    sintetizar,
    stream_chat_eventos,
    transcribir,
)
from app.services.avisos import ServicioAvisos
from app.services.memoria import ServicioRecuerdos
from app.services.notas_listas import ServicioNotasListas
from app.tools import ContextoHerramientas, RegistroHerramientas

_TAREAS_EXTRACCION: set[asyncio.Task[None]] = set()


def _descartar_tarea(tarea: asyncio.Task[None]) -> None:
    _TAREAS_EXTRACCION.discard(tarea)


Emitir = Callable[[dict[str, object]], Awaitable[None]]

MAX_LONGITUD_FRASE = 140
FIN_DE_FRASE = frozenset(".!?…\n")
VENTANA_TURNOS = 12
MAX_ITERACIONES_HERRAMIENTAS = 5
TITULO_POR_DEFECTO = {"es": "Nueva conversación", "en": "New conversation"}
TEXTO_LIMITE_HERRAMIENTAS = {
    "es": (
        "No he podido completar la solicitud con las Herramientas disponibles. "
        "¿Puedes reformularla?"
    ),
    "en": "I couldn't complete the request with the available tools. Could you rephrase it?",
}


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
            "Use the available tools when you need current data or to perform an action; if a "
            "tool returns an error, explain it naturally without making results up. "
            "When you use web search, briefly cite the sources it returns. "
            f"The user's current local date and time is {fecha} ({zona_horaria})."
        )
    return (
        "Eres Vox, un asistente de voz cercano y claro. Responde en español, de forma breve y "
        "natural, como en una conversación hablada, sin markdown ni listas largas. "
        "Usa las Herramientas disponibles cuando necesites datos actuales o realizar una acción; "
        "si una Herramienta devuelve un error, explícalo con naturalidad sin inventar resultados. "
        "Cuando uses la búsqueda web, cita brevemente las fuentes que devuelve. "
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


def _evento_turn_failed(
    turno_id: uuid.UUID, code: str, *, retry_after: int | None = None
) -> dict[str, object]:
    evento: dict[str, object] = {
        "type": "turn.failed",
        "turno_id": str(turno_id),
        "code": code,
    }
    if retry_after is not None:
        evento["retry_after"] = retry_after
    return evento


@dataclass
class _EstadoTurno:
    texto_asistente: str = ""
    secuencia: int = 0
    herramientas: list[dict[str, Any]] = field(default_factory=list)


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
        registro: RegistroHerramientas,
        conversacion_id: uuid.UUID | None = None,
        servicio_recuerdos: ServicioRecuerdos | None = None,
        servicio_notas_listas: ServicioNotasListas | None = None,
        servicio_avisos: ServicioAvisos | None = None,
        conexion_id: str | None = None,
        timeout_seconds: float = 60.0,
        trazas: Trazas | None = None,
    ) -> None:
        self._sessionmaker = sessionmaker
        self.perfil_id = perfil_id
        self.idioma = idioma
        self.zona_horaria = zona_horaria
        self.proveedor = proveedor
        self.registro = registro
        self.conversacion_id = conversacion_id
        self.conexion_id = conexion_id
        self._timeout_seconds = timeout_seconds
        self._trazas = trazas if trazas is not None else TRAZAS_NOOP
        self.cancelacion_por_desconexion = False
        self._servicio_recuerdos = servicio_recuerdos
        self._servicio_notas_listas = servicio_notas_listas or ServicioNotasListas(
            sessionmaker=sessionmaker,
            perfil_id=perfil_id,
        )
        self._servicio_avisos = servicio_avisos or ServicioAvisos(
            sessionmaker=sessionmaker,
            perfil_id=perfil_id,
        )

    async def conversacion_disponible(self, conversacion_id: uuid.UUID) -> bool:
        async with self._sessionmaker() as session:
            conversacion = await session.get(Conversacion, conversacion_id)
            return conversacion is not None and conversacion.perfil_id == self.perfil_id

    def _conversacion_id_str(self) -> str | None:
        return str(self.conversacion_id) if self.conversacion_id is not None else None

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

    async def _resumir(
        self,
        anterior: str | None,
        turnos: list[Turno],
        *,
        metricas: MetricasTurno | None = None,
    ) -> str:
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
            timeout_seconds=self._timeout_seconds,
            metricas=metricas,
            operacion="resumen",
            trazas=self._trazas,
            conversacion_id=self._conversacion_id_str(),
        )

    async def _resumen_actualizado(
        self, recientes: list[Turno], *, metricas: MetricasTurno | None = None
    ) -> str | None:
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
            resumen = await self._resumir(conversacion.resumen, pendientes, metricas=metricas)
        except ProveedorError as exc:
            log_event(
                "summary_failed",
                level="warning",
                perfil_id=str(self.perfil_id),
                conversacion_id=str(self.conversacion_id),
                code=exc.code,
            )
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

    async def construir_mensajes(
        self, texto_usuario: str, *, metricas: MetricasTurno | None = None
    ) -> list[dict[str, Any]]:
        system = construir_system_prompt(idioma=self.idioma, zona_horaria=self.zona_horaria)
        if self._servicio_recuerdos is not None:
            try:
                recuerdos = await self._servicio_recuerdos.recuperar(
                    texto_usuario, metricas=metricas
                )
            except Exception as exc:
                log_event(
                    "memory_retrieval_failed",
                    level="warning",
                    perfil_id=str(self.perfil_id),
                    error_type=type(exc).__name__,
                )
                recuerdos = []
                if metricas is not None:
                    metricas.anotar_recuperacion(recuerdos=0, modo="fallback")
            if recuerdos:
                etiqueta = (
                    "Relevant user memories"
                    if self.idioma == "en"
                    else "Recuerdos relevantes del Usuario"
                )
                listado = "\n".join(f"- {recuerdo.contenido}" for recuerdo in recuerdos)
                system = f"{system}\n\n{etiqueta}:\n{listado}"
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
                resumen = await self._resumen_actualizado(recientes, metricas=metricas)
        if resumen:
            etiqueta = (
                "Conversation summary so far"
                if self.idioma == "en"
                else "Resumen de la conversación hasta ahora"
            )
            system = f"{system}\n\n{etiqueta}:\n{resumen}"
        mensajes: list[dict[str, Any]] = [{"role": "system", "content": system}]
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
        herramientas: list[dict[str, Any]] | None = None,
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
                herramientas=list(herramientas or []),
            )
            session.add(turno)
            if orden == 0 and texto_usuario.strip():
                conversacion.titulo = texto_usuario.strip()[:60]
            conversacion.actualizada_en = datetime.now(UTC)
            await session.commit()

    async def _persistir_fallido(
        self,
        turno_id: uuid.UUID,
        texto_usuario: str,
        texto_asistente: str,
        herramientas: list[dict[str, Any]] | None = None,
    ) -> None:
        await self._persistir_turno(
            turno_id=turno_id,
            texto_usuario=texto_usuario,
            texto_asistente=texto_asistente,
            estado="fallido",
            herramientas=herramientas,
        )

    async def _paso_chat(
        self,
        *,
        turno_id: uuid.UUID,
        mensajes: list[dict[str, Any]],
        herramientas: list[dict[str, Any]] | None,
        troceador: TroceadorFrases,
        estado: _EstadoTurno,
        emitir: Emitir,
        metricas: MetricasTurno,
    ) -> tuple[str, list[LlamadaHerramienta]]:
        """Un paso de streaming del modelo: emite texto/TTS y devuelve las llamadas pedidas."""
        texto = ""
        llamadas: list[LlamadaHerramienta] = []
        async with contextlib.aclosing(
            stream_chat_eventos(
                self.proveedor,
                mensajes,
                herramientas=herramientas,
                timeout_seconds=self._timeout_seconds,
                metricas=metricas,
                trazas=self._trazas,
                conversacion_id=self._conversacion_id_str(),
            )
        ) as eventos:
            async for evento in eventos:
                if isinstance(evento, DeltaTexto):
                    metricas.marcar("primer_delta_llm")
                    texto += evento.texto
                    estado.texto_asistente += evento.texto
                    await emitir(
                        {
                            "type": "assistant.delta",
                            "turno_id": str(turno_id),
                            "delta": evento.texto,
                        }
                    )
                    for frase in troceador.agregar(evento.texto):
                        metricas.marcar("tts_inicio")
                        audio_frase = await sintetizar(
                            self.proveedor,
                            texto=frase,
                            idioma=self.idioma,
                            timeout_seconds=self._timeout_seconds,
                            metricas=metricas,
                            trazas=self._trazas,
                        )
                        metricas.marcar("tts_listo")
                        await emitir(_evento_audio(turno_id, estado.secuencia, audio_frase))
                        metricas.marcar("primer_audio")
                        estado.secuencia += 1
                else:
                    llamadas.append(evento)
        return texto, llamadas

    async def _ejecutar_herramienta(
        self,
        *,
        turno_id: uuid.UUID,
        llamada: LlamadaHerramienta,
        contexto: ContextoHerramientas,
        estado: _EstadoTurno,
        emitir: Emitir,
        metricas: MetricasTurno,
    ) -> str:
        """Ejecuta una Herramienta, emite su actividad y devuelve el resultado JSON al modelo."""
        await emitir(
            {
                "type": "tool.activity",
                "turno_id": str(turno_id),
                "call_id": llamada.id,
                "tool": llamada.nombre,
                "phase": "start",
            }
        )
        metricas.iniciar_herramienta(call_id=llamada.id, nombre=llamada.nombre)
        with self._trazas.abrir_span(
            f"execute_tool {llamada.nombre}",
            atributos={
                "gen_ai.operation.name": OPERACION_HERRAMIENTA,
                "gen_ai.tool.name": llamada.nombre,
                "gen_ai.tool.call.id": llamada.id,
                "gen_ai.tool.type": "function",
                "gen_ai.conversation.id": self._conversacion_id_str(),
            },
            tipo="interno",
        ) as span_tool:
            try:
                resultado = await self.registro.ejecutar(
                    llamada.nombre, llamada.argumentos, contexto
                )
            except Exception:
                metricas.finalizar_herramienta(call_id=llamada.id, ok=False, error="error_interno")
                span_tool.poner("vox.tool.ok", False)
                span_tool.poner_duracion("vox.tool.duracion_ms")
                span_tool.marcar_error("error_interno")
                raise
            error_herramienta = resultado.error.code if resultado.error is not None else None
            metricas.finalizar_herramienta(
                call_id=llamada.id,
                ok=resultado.ok,
                error=error_herramienta,
            )
            span_tool.poner("vox.tool.ok", resultado.ok)
            span_tool.poner_duracion("vox.tool.duracion_ms")
            if not resultado.ok:
                span_tool.marcar_error(error_herramienta or "error_interno")
        if resultado.accion_navegador is not None:
            await emitir(
                {
                    "type": "browser.action",
                    "turno_id": str(turno_id),
                    "call_id": llamada.id,
                    "url": resultado.accion_navegador,
                }
            )
        if resultado.fuentes:
            await emitir(
                {
                    "type": "web.sources",
                    "turno_id": str(turno_id),
                    "call_id": llamada.id,
                    "fuentes": resultado.fuentes,
                }
            )
        await emitir(
            {
                "type": "tool.activity",
                "turno_id": str(turno_id),
                "call_id": llamada.id,
                "tool": llamada.nombre,
                "phase": "end",
                "ok": resultado.ok,
            }
        )
        uso: dict[str, Any] = {"nombre": llamada.nombre, "ok": resultado.ok}
        if resultado.error is not None:
            uso["error"] = resultado.error.code
        if resultado.fuentes:
            uso["fuentes"] = list(resultado.fuentes)
        estado.herramientas.append(uso)
        log_event(
            "tool",
            connection_id=self.conexion_id,
            turno_id=str(turno_id),
            tool=llamada.nombre,
            ok=resultado.ok,
            error=resultado.error.code if resultado.error is not None else None,
        )
        return json.dumps(resultado.para_modelo(), ensure_ascii=False)

    async def _emitir_texto_respaldo(
        self,
        *,
        turno_id: uuid.UUID,
        troceador: TroceadorFrases,
        estado: _EstadoTurno,
        emitir: Emitir,
        metricas: MetricasTurno,
    ) -> None:
        texto = TEXTO_LIMITE_HERRAMIENTAS.get(self.idioma, TEXTO_LIMITE_HERRAMIENTAS["es"])
        estado.texto_asistente += texto
        await emitir({"type": "assistant.delta", "turno_id": str(turno_id), "delta": texto})
        for frase in troceador.agregar(texto):
            metricas.marcar("tts_inicio")
            audio_frase = await sintetizar(
                self.proveedor,
                texto=frase,
                idioma=self.idioma,
                timeout_seconds=self._timeout_seconds,
                metricas=metricas,
                trazas=self._trazas,
            )
            metricas.marcar("tts_listo")
            await emitir(_evento_audio(turno_id, estado.secuencia, audio_frase))
            metricas.marcar("primer_audio")
            estado.secuencia += 1

    def _programar_extraccion(
        self,
        *,
        turno_id: uuid.UUID,
        texto_usuario: str,
        texto_asistente: str,
    ) -> None:
        if self._servicio_recuerdos is None:
            return
        tarea = asyncio.create_task(
            self._servicio_recuerdos.extraer_de_turno(
                turno_id=turno_id,
                texto_usuario=texto_usuario,
                texto_asistente=texto_asistente,
                idioma=self.idioma,
                conversacion_id=self._conversacion_id_str(),
            )
        )
        _TAREAS_EXTRACCION.add(tarea)
        tarea.add_done_callback(_descartar_tarea)

    def _registrar_turno(
        self,
        *,
        turno_id: uuid.UUID,
        estado: _EstadoTurno,
        estado_turno: EstadoTurno,
        inicio: float,
        metricas: MetricasTurno,
        error_code: str | None = None,
        span_turno: SpanVox | None = None,
    ) -> None:
        if span_turno is not None:
            span_turno.poner("vox.turn.status", estado_turno)
            if estado_turno == "fallido":
                span_turno.marcar_error(error_code or "error_interno")
        herramientas = [
            {
                "nombre": herramienta.get("nombre"),
                "ok": bool(herramienta.get("ok")),
                **(
                    {"error": herramienta.get("error")}
                    if herramienta.get("error") is not None
                    else {}
                ),
            }
            for herramienta in estado.herramientas
        ]
        log_event(
            "turn",
            connection_id=self.conexion_id,
            turno_id=str(turno_id),
            perfil_id=str(self.perfil_id),
            conversacion_id=str(self.conversacion_id) if self.conversacion_id else None,
            estado=estado_turno,
            duration_ms=round((time.perf_counter() - inicio) * 1000, 2),
            tools=herramientas,
            error_code=error_code,
        )
        metricas.marcar("fin")
        log_event(
            "turn_metrics",
            connection_id=self.conexion_id,
            turno_id=str(turno_id),
            perfil_id=str(self.perfil_id),
            conversacion_id=str(self.conversacion_id) if self.conversacion_id else None,
            **metricas.resumen(estado=estado_turno, error_code=error_code),
        )

    async def procesar_audio(
        self,
        *,
        turno_id: uuid.UUID,
        audio: bytes,
        mime: str,
        emitir: Emitir,
    ) -> None:
        atributos: dict[str, Any] = {
            "gen_ai.operation.name": OPERACION_TURNO,
            "gen_ai.agent.name": "vox",
            "gen_ai.provider.name": nombre_proveedor_genai(
                self.proveedor.modelos.chat, self.proveedor.base_url
            ),
            "gen_ai.request.model": self.proveedor.modelos.chat,
            "gen_ai.conversation.id": self._conversacion_id_str(),
            "vox.turno_id": str(turno_id),
            "vox.idioma": self.idioma,
        }
        with self._trazas.abrir_span(SPAN_TURNO, atributos=atributos, tipo="interno") as span_turno:
            try:
                await self._procesar_audio_interno(
                    turno_id=turno_id,
                    audio=audio,
                    mime=mime,
                    emitir=emitir,
                    span_turno=span_turno,
                )
            except asyncio.CancelledError:
                if span_turno.estado_turno is None:
                    if self.cancelacion_por_desconexion:
                        span_turno.poner("vox.turn.status", "fallido")
                        span_turno.marcar_error("conexion_perdida")
                    else:
                        span_turno.poner("vox.turn.status", "interrumpido")
                raise
            except Exception:
                if span_turno.estado_turno is None:
                    span_turno.poner("vox.turn.status", "fallido")
                    span_turno.marcar_error("error_interno")
                raise
            finally:
                if span_turno.estado_turno is None:
                    span_turno.poner("vox.turn.status", "fallido")
                    span_turno.marcar_error("error_interno")

    async def _procesar_audio_interno(
        self,
        *,
        turno_id: uuid.UUID,
        audio: bytes,
        mime: str,
        emitir: Emitir,
        span_turno: SpanVox,
    ) -> None:
        texto_usuario = ""
        estado = _EstadoTurno()
        metricas = MetricasTurno()
        inicio = time.perf_counter()
        persistido = False
        try:
            try:
                texto_usuario = await transcribir(
                    self.proveedor,
                    audio=audio,
                    mime=mime,
                    idioma=self.idioma,
                    timeout_seconds=self._timeout_seconds,
                    metricas=metricas,
                    trazas=self._trazas,
                )
            except ProveedorError as exc:
                await self._persistir_fallido(turno_id, "", "")
                persistido = True
                await emitir(_evento_turn_failed(turno_id, exc.code, retry_after=exc.retry_after))
                self._registrar_turno(
                    turno_id=turno_id,
                    estado=estado,
                    estado_turno="fallido",
                    inicio=inicio,
                    metricas=metricas,
                    error_code=exc.code,
                    span_turno=span_turno,
                )
                return
            metricas.marcar("stt_fin")
            if not texto_usuario:
                await self._persistir_fallido(turno_id, "", "")
                persistido = True
                await emitir(_evento_turn_failed(turno_id, "sin_voz"))
                self._registrar_turno(
                    turno_id=turno_id,
                    estado=estado,
                    estado_turno="fallido",
                    inicio=inicio,
                    metricas=metricas,
                    error_code="sin_voz",
                    span_turno=span_turno,
                )
                return

            await emitir(
                {"type": "transcript.user", "turno_id": str(turno_id), "text": texto_usuario}
            )
            mensajes = await self.construir_mensajes(texto_usuario, metricas=metricas)
            metricas.marcar("contexto_fin")
            troceador = TroceadorFrases()
            definiciones = self.registro.definiciones()
            contexto = ContextoHerramientas(
                zona_horaria=self.zona_horaria,
                idioma=self.idioma,
                perfil_id=self.perfil_id,
                turno_id=turno_id,
                proveedor=self.proveedor,
                servicio_recuerdos=self._servicio_recuerdos,
                servicio_notas_listas=self._servicio_notas_listas,
                servicio_avisos=self._servicio_avisos,
                metricas=metricas,
            )
            try:
                agotado = True
                for _ in range(MAX_ITERACIONES_HERRAMIENTAS):
                    texto_paso, llamadas = await self._paso_chat(
                        turno_id=turno_id,
                        mensajes=mensajes,
                        herramientas=definiciones,
                        troceador=troceador,
                        estado=estado,
                        emitir=emitir,
                        metricas=metricas,
                    )
                    metricas.contar_paso()
                    if not llamadas:
                        agotado = False
                        break
                    mensajes.append(
                        {
                            "role": "assistant",
                            "content": texto_paso or None,
                            "tool_calls": [
                                {
                                    "id": llamada.id,
                                    "type": "function",
                                    "function": {
                                        "name": llamada.nombre,
                                        "arguments": llamada.argumentos,
                                    },
                                }
                                for llamada in llamadas
                            ],
                        }
                    )
                    for llamada in llamadas:
                        contenido = await self._ejecutar_herramienta(
                            turno_id=turno_id,
                            llamada=llamada,
                            contexto=contexto,
                            estado=estado,
                            emitir=emitir,
                            metricas=metricas,
                        )
                        mensajes.append(
                            {
                                "role": "tool",
                                "tool_call_id": llamada.id,
                                "content": contenido,
                            }
                        )
                if agotado:
                    log_event(
                        "tool_limit_reached",
                        level="warning",
                        connection_id=self.conexion_id,
                        turno_id=str(turno_id),
                        max_iterations=MAX_ITERACIONES_HERRAMIENTAS,
                    )
                    await self._paso_chat(
                        turno_id=turno_id,
                        mensajes=mensajes,
                        herramientas=None,
                        troceador=troceador,
                        estado=estado,
                        emitir=emitir,
                        metricas=metricas,
                    )
                    if not estado.texto_asistente.strip():
                        await self._emitir_texto_respaldo(
                            turno_id=turno_id,
                            troceador=troceador,
                            estado=estado,
                            emitir=emitir,
                            metricas=metricas,
                        )
                resto = troceador.vaciar()
                if resto is not None:
                    metricas.marcar("tts_inicio")
                    audio_resto = await sintetizar(
                        self.proveedor,
                        texto=resto,
                        idioma=self.idioma,
                        timeout_seconds=self._timeout_seconds,
                        metricas=metricas,
                        trazas=self._trazas,
                    )
                    metricas.marcar("tts_listo")
                    await emitir(_evento_audio(turno_id, estado.secuencia, audio_resto))
                    metricas.marcar("primer_audio")
                    estado.secuencia += 1
            except ProveedorError as exc:
                await self._persistir_fallido(
                    turno_id, texto_usuario, estado.texto_asistente, estado.herramientas
                )
                persistido = True
                await emitir(_evento_turn_failed(turno_id, exc.code, retry_after=exc.retry_after))
                self._registrar_turno(
                    turno_id=turno_id,
                    estado=estado,
                    estado_turno="fallido",
                    inicio=inicio,
                    metricas=metricas,
                    error_code=exc.code,
                    span_turno=span_turno,
                )
                return

            await self._persistir_turno(
                turno_id=turno_id,
                texto_usuario=texto_usuario,
                texto_asistente=estado.texto_asistente,
                estado="completado",
                herramientas=estado.herramientas,
            )
            persistido = True
            self._registrar_turno(
                turno_id=turno_id,
                estado=estado,
                estado_turno="completado",
                inicio=inicio,
                metricas=metricas,
                span_turno=span_turno,
            )
            await emitir(
                {
                    "type": "assistant.done",
                    "turno_id": str(turno_id),
                    "text": estado.texto_asistente,
                    "status": "completado",
                }
            )
            self._programar_extraccion(
                turno_id=turno_id,
                texto_usuario=texto_usuario,
                texto_asistente=estado.texto_asistente,
            )
        except asyncio.CancelledError:
            if not persistido:
                estado_cancelado: EstadoTurno = (
                    "fallido" if self.cancelacion_por_desconexion else "interrumpido"
                )
                await self._persistir_turno(
                    turno_id=turno_id,
                    texto_usuario=texto_usuario,
                    texto_asistente=estado.texto_asistente,
                    estado=estado_cancelado,
                    herramientas=estado.herramientas,
                )
                persistido = True
                self._registrar_turno(
                    turno_id=turno_id,
                    estado=estado,
                    estado_turno=estado_cancelado,
                    inicio=inicio,
                    metricas=metricas,
                    error_code="conexion_perdida" if self.cancelacion_por_desconexion else None,
                    span_turno=span_turno,
                )
                if not self.cancelacion_por_desconexion:
                    with contextlib.suppress(Exception):
                        await emitir(
                            {
                                "type": "assistant.done",
                                "turno_id": str(turno_id),
                                "text": estado.texto_asistente,
                                "status": "interrumpido",
                            }
                        )
                    self._programar_extraccion(
                        turno_id=turno_id,
                        texto_usuario=texto_usuario,
                        texto_asistente=estado.texto_asistente,
                    )
            raise
        except Exception as exc:
            log_event(
                "turn_unexpected_error",
                level="error",
                connection_id=self.conexion_id,
                turno_id=str(turno_id),
                perfil_id=str(self.perfil_id),
                error_type=type(exc).__name__,
                error_code="error_interno",
            )
            if persistido:
                return
            try:
                await self._persistir_fallido(
                    turno_id, texto_usuario, estado.texto_asistente, estado.herramientas
                )
                persistido = True
            except Exception as persist_exc:
                log_event(
                    "turn_persist_failed",
                    level="error",
                    connection_id=self.conexion_id,
                    turno_id=str(turno_id),
                    error_type=type(persist_exc).__name__,
                )
                self._registrar_turno(
                    turno_id=turno_id,
                    estado=estado,
                    estado_turno="fallido",
                    inicio=inicio,
                    metricas=metricas,
                    error_code="error_interno",
                    span_turno=span_turno,
                )
                return
            self._registrar_turno(
                turno_id=turno_id,
                estado=estado,
                estado_turno="fallido",
                inicio=inicio,
                metricas=metricas,
                error_code="error_interno",
                span_turno=span_turno,
            )
            with contextlib.suppress(Exception):
                await emitir(_evento_turn_failed(turno_id, "error_desconocido"))
