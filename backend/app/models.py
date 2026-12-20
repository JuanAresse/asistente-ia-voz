import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Perfil(Base):
    """Perfil anónimo por navegador; dueño de Conversaciones, Recuerdos y datos de Herramientas."""

    __tablename__ = "perfiles"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    idioma_preferido: Mapped[str] = mapped_column(String(8), nullable=False, server_default="es")
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
