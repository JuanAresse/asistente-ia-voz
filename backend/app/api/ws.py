import asyncio
import json
import time
import uuid
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.dialects.postgresql import insert

from app.config import Settings
from app.logging import log_event
from app.models import Perfil
from app.providers.config import ProveedorConfig
from app.providers.runtime import ProveedorResuelto, resolver_desde_cliente, resolver_desde_servidor
from app.rate_limit import ip_desde_websocket
from app.services.avisos import ConexionAvisos, HubAvisos, entregar_avisos_vencidos
from app.services.memoria import ServicioRecuerdos
from app.services.turnos import SesionConversacion
from app.tools import crear_registro

router = APIRouter()

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_TEXTO_BYTES = 16 * 1024
_TAREAS_LIMPIEZA_WS: set[asyncio.Task[None]] = set()


class SessionInit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["session.init"]
    perfil_id: uuid.UUID
    idioma: Literal["es", "en"] = "es"
    zona_horaria: str = Field(default="UTC", max_length=64)
    conversacion_id: uuid.UUID | None = None
    proveedor: ProveedorConfig | None = None

    @field_validator("zona_horaria")
    @classmethod
    def _zona_iana_valida(cls, value: str) -> str:
        limpia = value.strip()
        if not limpia:
            raise ValueError("La zona horaria no puede estar vacía")
        try:
            ZoneInfo(limpia)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("La zona horaria debe ser una zona IANA válida") from exc
        return limpia


class UtteranceMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["utterance"]
    mime: str = Field(default="audio/webm", max_length=64, pattern=r"^audio/[a-z0-9.+-]+$")
    modo: Literal["pulsar_para_hablar", "manos_libres"] = "pulsar_para_hablar"
    duracion_ms: int | None = Field(default=None, ge=0, le=600_000)
    id_local: str | None = Field(default=None, max_length=64)


class CancelMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["cancel"]
    turno_id: uuid.UUID | None = None


class PingMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["ping"]


def _error(
    code: str,
    message: str = "",
    *,
    retry_after: int | None = None,
) -> dict[str, object]:
    error: dict[str, object] = {"code": code, "message": message}
    if retry_after is not None:
        error["retry_after"] = retry_after
    return {"type": "error", "error": error}


def _resolver_proveedor(
    init: SessionInit, settings: Settings, *, conexion_id: str
) -> tuple[ProveedorResuelto, str] | None:
    if init.proveedor is not None:
        return resolver_desde_cliente(init.proveedor, settings), "cliente"
    if settings.clave_servidor is not None:
        session_id = f"vox-{init.perfil_id}-{init.conversacion_id or conexion_id}"
        return resolver_desde_servidor(settings, session_id=session_id), "servidor"
    return None


@router.websocket("/ws/conversation")
async def conversacion(websocket: WebSocket) -> None:
    settings: Settings = websocket.app.state.settings
    sessionmaker = websocket.app.state.sessionmaker
    limiter = websocket.app.state.rate_limiter
    trazas = websocket.app.state.trazas
    conexion_id = uuid.uuid4().hex
    inicio_conexion = time.perf_counter()

    origin = websocket.headers.get("origin")
    if origin is not None:
        permitidos = {permitido.rstrip("/") for permitido in settings.cors_origins_list}
        if origin.strip().rstrip("/") not in permitidos:
            await websocket.close(code=1008)
            return

    bloqueo_envio = asyncio.Lock()

    async def emitir(evento: dict[str, object]) -> None:
        async with bloqueo_envio:
            await websocket.send_json(evento)

    ip = ip_desde_websocket(websocket)
    permitido, retry_after = limiter.permitir("ws", ip)
    await websocket.accept()
    if not permitido:
        await emitir(
            _error(
                "limite_velocidad",
                "Demasiadas conexiones desde tu IP; inténtalo más tarde",
                retry_after=retry_after,
            )
        )
        log_event(
            "ws_rate_limited",
            level="warning",
            connection_id=conexion_id,
            retry_after=retry_after,
        )
        await websocket.close(code=1008)
        return

    tarea_activa: asyncio.Task[None] | None = None
    hub_avisos: HubAvisos = websocket.app.state.hub_avisos
    conexion_aviso: ConexionAvisos | None = None
    sesion: SesionConversacion | None = None
    perfil_id: uuid.UUID | None = None

    async def cancelar_tarea_activa(*, por_desconexion: bool = False) -> None:
        nonlocal tarea_activa
        if tarea_activa is not None and not tarea_activa.done():
            if sesion is not None:
                sesion.cancelacion_por_desconexion = por_desconexion
            tarea_activa.cancel()
            await asyncio.gather(tarea_activa, return_exceptions=True)
        tarea_activa = None

    try:
        try:
            primer_mensaje = await websocket.receive()
        except WebSocketDisconnect:
            return
        if primer_mensaje["type"] == "websocket.disconnect":
            return
        texto_inicial = primer_mensaje.get("text")
        if texto_inicial is None or len(texto_inicial.encode("utf-8")) > MAX_TEXTO_BYTES:
            await emitir(_error("peticion_invalida", "Se esperaba session.init"))
            await websocket.close(code=1008)
            return
        try:
            init = SessionInit.model_validate_json(texto_inicial)
        except (ValidationError, ValueError):
            await emitir(_error("peticion_invalida", "Se esperaba session.init"))
            await websocket.close(code=1008)
            return

        perfil_id = init.perfil_id
        resuelto = _resolver_proveedor(init, settings, conexion_id=conexion_id)
        if resuelto is None:
            await emitir(_error("clave_requerida", "Configura tu Proveedor y Clave en la app"))
            await websocket.close(code=1008)
            return
        proveedor, clave_origen = resuelto

        async with sessionmaker() as session:
            await session.execute(
                insert(Perfil)
                .values(id=init.perfil_id, idioma_preferido=init.idioma)
                .on_conflict_do_update(
                    index_elements=[Perfil.id], set_={"idioma_preferido": init.idioma}
                )
            )
            await session.commit()

        servicio_recuerdos = ServicioRecuerdos(
            sessionmaker=sessionmaker,
            perfil_id=init.perfil_id,
            proveedor=proveedor,
            umbral_similitud=settings.memory_similarity_threshold,
            top_k=settings.memory_top_k,
            presupuesto_tokens=settings.memory_context_token_budget,
            timeout_seconds=settings.provider_timeout_seconds,
            trazas=trazas,
        )
        sesion = SesionConversacion(
            sessionmaker=sessionmaker,
            perfil_id=init.perfil_id,
            idioma=init.idioma,
            zona_horaria=init.zona_horaria,
            proveedor=proveedor,
            registro=crear_registro(
                open_meteo_geocoding_url=settings.open_meteo_geocoding_url,
                open_meteo_forecast_url=settings.open_meteo_forecast_url,
                busqueda_web_nativa=proveedor.capacidades.busqueda_web_nativa,
            ),
            servicio_recuerdos=servicio_recuerdos,
            conexion_id=conexion_id,
            timeout_seconds=settings.provider_timeout_seconds,
            trazas=trazas,
        )
        if init.conversacion_id is not None:
            if await sesion.conversacion_disponible(init.conversacion_id):
                sesion.conversacion_id = init.conversacion_id
            else:
                await emitir(
                    _error("conversacion_no_encontrada", "La Conversación no existe en tu Perfil")
                )

        await emitir(
            {
                "type": "session.ready",
                "capacidades": proveedor.capacidades.model_dump(),
                "clave_origen": clave_origen,
            }
        )
        log_event(
            "ws_session",
            connection_id=conexion_id,
            perfil_id=str(init.perfil_id),
            idioma=init.idioma,
            clave_origen=clave_origen,
            busqueda_web_nativa=proveedor.capacidades.busqueda_web_nativa,
            busqueda_web_modo=proveedor.busqueda_web_modo,
        )

        conexion_aviso = ConexionAvisos(
            perfil_id=init.perfil_id,
            idioma=init.idioma,
            proveedor=proveedor,
            emitir=emitir,
        )
        hub_avisos.registrar(conexion_aviso)
        try:
            await entregar_avisos_vencidos(
                sessionmaker=sessionmaker,
                hub=hub_avisos,
                perfil_ids=[init.perfil_id],
                timeout_seconds=settings.provider_timeout_seconds,
            )
        except Exception as exc:
            log_event(
                "avisos_delivery_on_connect_failed",
                level="warning",
                connection_id=conexion_id,
                perfil_id=str(init.perfil_id),
                error_type=type(exc).__name__,
            )

        metadatos_pendientes: UtteranceMeta | None = None

        while True:
            mensaje = await websocket.receive()
            if mensaje["type"] == "websocket.disconnect":
                break

            audio_bytes: bytes | None = mensaje.get("bytes")
            if audio_bytes is not None:
                meta = metadatos_pendientes
                metadatos_pendientes = None
                if meta is None:
                    continue
                await cancelar_tarea_activa()
                turno_id = uuid.uuid4()
                if len(audio_bytes) > MAX_AUDIO_BYTES:
                    await emitir(
                        {
                            "type": "turn.failed",
                            "turno_id": str(turno_id),
                            "code": "audio_demasiado_grande",
                        }
                    )
                    continue
                turno_permitido, espera_turno = limiter.permitir("turn", ip)
                if not turno_permitido:
                    log_event(
                        "turn_rate_limited",
                        level="warning",
                        connection_id=conexion_id,
                        turno_id=str(turno_id),
                        retry_after=espera_turno,
                    )
                    await emitir(
                        {
                            "type": "turn.failed",
                            "turno_id": str(turno_id),
                            "code": "limite_velocidad",
                            "retry_after": espera_turno,
                        }
                    )
                    continue
                conversacion_id = await sesion.asegurar_conversacion()
                await emitir(
                    {
                        "type": "turn.accepted",
                        "turno_id": str(turno_id),
                        "conversacion_id": str(conversacion_id),
                    }
                )
                tarea_activa = asyncio.create_task(
                    sesion.procesar_audio(
                        turno_id=turno_id, audio=audio_bytes, mime=meta.mime, emitir=emitir
                    )
                )
                continue

            texto = mensaje.get("text")
            if texto is None:
                continue
            if len(texto.encode("utf-8")) > MAX_TEXTO_BYTES:
                await emitir(_error("peticion_invalida", "Mensaje demasiado grande"))
                continue
            try:
                datos = json.loads(texto)
            except json.JSONDecodeError:
                await emitir(_error("peticion_invalida", "JSON no válido"))
                continue
            if not isinstance(datos, dict):
                await emitir(_error("peticion_invalida", "El mensaje debe ser un objeto JSON"))
                continue
            tipo = datos.get("type")

            if tipo == "utterance":
                try:
                    meta = UtteranceMeta.model_validate(datos)
                except ValidationError:
                    await emitir(_error("peticion_invalida", "Metadatos de utterance no válidos"))
                    continue
                await cancelar_tarea_activa()
                metadatos_pendientes = meta
            elif tipo == "cancel":
                try:
                    CancelMeta.model_validate(datos)
                except ValidationError:
                    await emitir(_error("peticion_invalida", "Mensaje cancel no válido"))
                    continue
                await cancelar_tarea_activa()
                metadatos_pendientes = None
            elif tipo == "ping":
                try:
                    PingMeta.model_validate(datos)
                except ValidationError:
                    await emitir(_error("peticion_invalida", "Mensaje ping no válido"))
                    continue
                await emitir({"type": "pong"})
            else:
                await emitir(_error("peticion_invalida", "Tipo de mensaje desconocido"))
    except WebSocketDisconnect:
        pass
    finally:

        async def limpiar_conexion() -> None:
            if conexion_aviso is not None:
                hub_avisos.desregistrar(conexion_aviso)
            await cancelar_tarea_activa(por_desconexion=True)
            log_event(
                "ws_close",
                connection_id=conexion_id,
                perfil_id=str(perfil_id) if perfil_id is not None else None,
                duration_ms=round((time.perf_counter() - inicio_conexion) * 1000, 2),
            )

        tarea_limpieza = asyncio.create_task(limpiar_conexion())
        _TAREAS_LIMPIEZA_WS.add(tarea_limpieza)
        tarea_limpieza.add_done_callback(_TAREAS_LIMPIEZA_WS.discard)
        try:
            await asyncio.shield(tarea_limpieza)
        except asyncio.CancelledError:
            raise
