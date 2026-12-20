import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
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


class Conversacion(Base):
    """Hilo de Turnos entre el Usuario y Vox, guardado en el Perfil."""

    __tablename__ = "conversaciones"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    perfil_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("perfiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    titulo: Mapped[str] = mapped_column(String(120), nullable=False)
    idioma: Mapped[str] = mapped_column(String(8), nullable=False, server_default="es")
    resumen: Mapped[str | None] = mapped_column(Text, nullable=True)
    resumen_hasta_orden: Mapped[int | None] = mapped_column(Integer, nullable=True)
    creada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Turno(Base):
    """Intervención completa de una Conversación: lo dicho por el Usuario y la respuesta de Vox."""

    __tablename__ = "turnos"
    __table_args__ = (
        UniqueConstraint("conversacion_id", "orden", name="uq_turnos_conversacion_orden"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    conversacion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversaciones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    orden: Mapped[int] = mapped_column(Integer, nullable=False)
    texto_usuario: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    texto_asistente: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    estado: Mapped[str] = mapped_column(String(16), nullable=False)
    herramientas: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
