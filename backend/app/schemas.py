import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.providers.config import (
    CapacidadesProveedor,
    ClaveOrigen,
    ModelosProveedor,
    PresetProveedor,
    VocesProveedor,
)


class PerfilOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idioma_preferido: str
    creado_en: datetime


class PerfilUpdate(BaseModel):
    """Cambios permitidos del Perfil; el idioma de conversación es español o inglés."""

    model_config = ConfigDict(extra="forbid")

    idioma_preferido: Literal["es", "en"]


class ProveedorDefaultsOut(BaseModel):
    clave_origen: ClaveOrigen
    preset: PresetProveedor
    base_url: str
    modelos: ModelosProveedor
    voces: VocesProveedor
    usar_busqueda_web_nativa: bool


class ValidacionProveedorOut(BaseModel):
    valida: bool
    capacidades: CapacidadesProveedor


class TurnoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    orden: int
    texto_usuario: str
    texto_asistente: str
    estado: str
    herramientas: list[dict[str, Any]]
    creado_en: datetime


class ConversacionResumenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    titulo: str
    idioma: str
    creada_en: datetime
    actualizada_en: datetime


class ConversacionDetalleOut(ConversacionResumenOut):
    turnos: list[TurnoOut]


class RecuerdoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    perfil_id: uuid.UUID
    contenido: str
    critico: bool
    origen_turno_id: uuid.UUID | None
    creado_en: datetime
    actualizado_en: datetime


class NotaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    perfil_id: uuid.UUID
    contenido: str
    creado_en: datetime
    actualizado_en: datetime


class ElementoListaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lista_id: uuid.UUID
    texto: str
    hecho: bool
    posicion: int


class ListaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    perfil_id: uuid.UUID
    nombre: str
    creada_en: datetime
    elementos: list[ElementoListaOut]


class AvisoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    perfil_id: uuid.UUID
    tipo: str
    texto: str
    due_at: datetime
    estado: str
    entregado_en: datetime | None
    creado_en: datetime


class ExportacionPerfilOut(BaseModel):
    """Exportación JSON completa de la Memoria de un Perfil."""

    perfil: PerfilOut
    exportado_en: datetime
    conversaciones: list[ConversacionDetalleOut]
    recuerdos: list[RecuerdoOut]
    notas: list[NotaOut] = Field(default_factory=list)
    listas: list[ListaOut] = Field(default_factory=list)
    avisos: list[AvisoOut] = Field(default_factory=list)
