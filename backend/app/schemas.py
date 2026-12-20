import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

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
