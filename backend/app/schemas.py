import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class PerfilOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    idioma_preferido: str
    creado_en: datetime
