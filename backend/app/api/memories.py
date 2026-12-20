import json
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.api.deps import PerfilIdDep, SessionDep
from app.config import Settings
from app.domain.recuerdos import es_critico, limpiar_contenido, normalizar_contenido
from app.errors import ApiError
from app.logging import LOGGER_NAME
from app.models import Recuerdo
from app.providers.config import ProveedorConfig
from app.providers.runtime import (
    ProveedorResuelto,
    crear_embeddings,
    resolver_desde_cliente,
    resolver_desde_servidor,
)
from app.schemas import RecuerdoOut

logger = logging.getLogger(LOGGER_NAME)

router = APIRouter(tags=["recuerdos"])


class RecuerdoUpdate(BaseModel):
    contenido: str = Field(min_length=1, max_length=2000)
    critico: bool | None = None
    proveedor: ProveedorConfig | None = None

    @field_validator("contenido")
    @classmethod
    def _no_vacio(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("El contenido no puede estar vacío")
        return value


async def _recuerdo_del_perfil(
    session: SessionDep, recuerdo_id: uuid.UUID, perfil_id: uuid.UUID
) -> Recuerdo:
    recuerdo = await session.get(Recuerdo, recuerdo_id)
    if recuerdo is None or recuerdo.perfil_id != perfil_id:
        raise ApiError(404, "recuerdo_no_encontrado", "El Recuerdo no existe en tu Perfil")
    return recuerdo


def _proveedor_para_reembebido(
    config: ProveedorConfig | None, settings: Settings
) -> ProveedorResuelto | None:
    if config is not None:
        return resolver_desde_cliente(config, settings)
    if settings.clave_servidor is not None:
        return resolver_desde_servidor(settings)
    return None


@router.get("/memories", response_model=list[RecuerdoOut])
async def list_memories(perfil_id: PerfilIdDep, session: SessionDep) -> list[Recuerdo]:
    resultado = await session.execute(
        select(Recuerdo)
        .where(Recuerdo.perfil_id == perfil_id)
        .order_by(Recuerdo.actualizado_en.desc(), Recuerdo.creado_en.desc())
    )
    return list(resultado.scalars().all())


@router.get("/memories/{recuerdo_id}", response_model=RecuerdoOut)
async def get_memory(
    recuerdo_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep
) -> Recuerdo:
    return await _recuerdo_del_perfil(session, recuerdo_id, perfil_id)


@router.patch("/memories/{recuerdo_id}", response_model=RecuerdoOut)
async def update_memory(
    recuerdo_id: uuid.UUID,
    body: RecuerdoUpdate,
    perfil_id: PerfilIdDep,
    session: SessionDep,
    request: Request,
) -> Recuerdo:
    recuerdo = await _recuerdo_del_perfil(session, recuerdo_id, perfil_id)
    limpio = limpiar_contenido(body.contenido)
    normalizado = normalizar_contenido(limpio)
    duplicado = await session.scalar(
        select(Recuerdo.id).where(
            Recuerdo.perfil_id == perfil_id,
            Recuerdo.contenido_normalizado == normalizado,
            Recuerdo.id != recuerdo.id,
        )
    )
    if duplicado is not None:
        raise ApiError(409, "recuerdo_duplicado", "Ya existe un Recuerdo con ese contenido")
    cambio_contenido = normalizado != recuerdo.contenido_normalizado
    settings: Settings = request.app.state.settings
    proveedor = _proveedor_para_reembebido(body.proveedor, settings)
    if proveedor is not None and proveedor.capacidades.embeddings:
        try:
            vectores = await crear_embeddings(proveedor, [limpio])
        except Exception as exc:
            logger.warning(
                json.dumps(
                    {
                        "event": "memory_embedding_failed",
                        "perfil_id": str(perfil_id),
                        "error_type": type(exc).__name__,
                    }
                )
            )
            if cambio_contenido:
                recuerdo.embedding = None
        else:
            recuerdo.embedding = list(vectores[0]) if vectores else None
    elif cambio_contenido:
        recuerdo.embedding = None
    recuerdo.contenido = limpio
    recuerdo.contenido_normalizado = normalizado
    if body.critico is not None:
        recuerdo.critico = body.critico
    elif cambio_contenido:
        recuerdo.critico = recuerdo.critico or es_critico(limpio)
    recuerdo.actualizado_en = datetime.now(UTC)
    await session.commit()
    await session.refresh(recuerdo)
    return recuerdo


@router.delete("/memories/{recuerdo_id}", status_code=204)
async def delete_memory(
    recuerdo_id: uuid.UUID, perfil_id: PerfilIdDep, session: SessionDep
) -> Response:
    recuerdo = await _recuerdo_del_perfil(session, recuerdo_id, perfil_id)
    await session.delete(recuerdo)
    await session.commit()
    return Response(status_code=204)
