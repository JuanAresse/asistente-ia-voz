import asyncio
import json
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.dialects.postgresql import insert

from app.config import Settings
from app.logging import LOGGER_NAME
from app.models import Perfil
from app.providers.config import ProveedorConfig
from app.providers.runtime import ProveedorResuelto, resolver_desde_cliente, resolver_desde_servidor
from app.services.avisos import ConexionAvisos, HubAvisos, entregar_avisos_vencidos
from app.services.memoria import ServicioRecuerdos
from app.services.turnos import SesionConversacion
from app.tools import crear_registro

router = APIRouter()
logger = logging.getLogger(LOGGER_NAME)

MAX_AUDIO_BYTES = 10 * 1024 * 1024


class SessionInit(BaseModel):
    type: Literal["session.init"]
    perfil_id: uuid.UUID
    idioma: Literal["es", "en"] = "es"
    zona_horaria: str = Field(default="UTC", max_length=64)
    conversacion_id: uuid.UUID | None = None
    proveedor: ProveedorConfig | None = None


class UtteranceMeta(BaseModel):
    type: Literal["utterance"]
    mime: str = Field(default="audio/webm", max_length=64, pattern=r"^audio/[a-z0-9.+-]+$")
    modo: Literal["pulsar_para_hablar", "manos_libres"] = "pulsar_para_hablar"


def _error(code: str, message: str = "") -> dict[str, object]:
    return {"type": "error", "error": {"code": code, "message": message}}


def _resolver_proveedor(
    init: SessionInit, settings: Settings
) -> tuple[ProveedorResuelto, str] | None:
    if init.proveedor is not None:
        return resolver_desde_cliente(init.proveedor, settings), "cliente"
    if settings.clave_servidor is not None:
        return resolver_desde_servidor(settings), "servidor"
    return None


@router.websocket("/ws/conversation")
async def conversacion(websocket: WebSocket) -> None:
    settings: Settings = websocket.app.state.settings
    sessionmaker = websocket.app.state.sessionmaker

    origin = websocket.headers.get("origin")
    if origin is not None and origin not in settings.cors_origins_list:
        await websocket.close(code=1008)
        return
    await websocket.accept()

    bloqueo_envio = asyncio.Lock()

    async def emitir(evento: dict[str, object]) -> None:
        async with bloqueo_envio:
            await websocket.send_json(evento)

    tarea_activa: asyncio.Task[None] | None = None
    hub_avisos: HubAvisos = websocket.app.state.hub_avisos
    conexion_aviso: ConexionAvisos | None = None

    async def cancelar_tarea_activa() -> None:
        nonlocal tarea_activa
        if tarea_activa is not None and not tarea_activa.done():
            tarea_activa.cancel()
            await asyncio.gather(tarea_activa, return_exceptions=True)
        tarea_activa = None

    try:
        try:
            init = SessionInit.model_validate_json(await websocket.receive_text())
        except (WebSocketDisconnect, ValidationError, ValueError):
            await emitir(_error("peticion_invalida", "Se esperaba session.init"))
            await websocket.close(code=1008)
            return

        resuelto = _resolver_proveedor(init, settings)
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
            logger.warning(
                json.dumps(
                    {
                        "event": "avisos_delivery_on_connect_failed",
                        "perfil_id": str(init.perfil_id),
                        "error_type": type(exc).__name__,
                    }
                )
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
            try:
                datos = json.loads(texto)
            except json.JSONDecodeError:
                await emitir(_error("peticion_invalida", "JSON no válido"))
                continue
            tipo = datos.get("type") if isinstance(datos, dict) else None

            if tipo == "utterance":
                try:
                    meta = UtteranceMeta.model_validate(datos)
                except ValidationError:
                    await emitir(_error("peticion_invalida", "Metadatos de utterance no válidos"))
                    continue
                await cancelar_tarea_activa()
                metadatos_pendientes = meta
            elif tipo == "cancel":
                await cancelar_tarea_activa()
                metadatos_pendientes = None
            elif tipo == "ping":
                await emitir({"type": "pong"})
            else:
                await emitir(_error("peticion_invalida", "Tipo de mensaje desconocido"))
    except WebSocketDisconnect:
        pass
    finally:
        if conexion_aviso is not None:
            hub_avisos.desregistrar(conexion_aviso)
        await cancelar_tarea_activa()
