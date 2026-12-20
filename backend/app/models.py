import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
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


class Recuerdo(Base):
    """Hecho o preferencia estable sobre el Usuario, con embedding pgvector por Perfil."""

    __tablename__ = "recuerdos"
    __table_args__ = (
        UniqueConstraint(
            "perfil_id", "contenido_normalizado", name="uq_recuerdos_perfil_contenido"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    perfil_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("perfiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contenido: Mapped[str] = mapped_column(Text, nullable=False)
    contenido_normalizado: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(), nullable=True)
    critico: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    origen_turno_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Nota(Base):
    """Texto libre del Usuario guardado en su Perfil."""

    __tablename__ = "notas"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    perfil_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("perfiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    contenido: Mapped[str] = mapped_column(Text, nullable=False)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Lista(Base):
    """Colección con nombre de elementos del Perfil; nombre único sin distinguir mayúsculas."""

    __tablename__ = "listas"
    __table_args__ = (
        UniqueConstraint("perfil_id", "nombre_normalizado", name="uq_listas_perfil_nombre"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    perfil_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("perfiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    nombre_normalizado: Mapped[str] = mapped_column(String(240), nullable=False)
    creada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ElementoLista(Base):
    """Elemento de una Lista, con estado hecho/pendiente y posición."""

    __tablename__ = "elementos_lista"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    lista_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("listas.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    hecho: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    posicion: Mapped[int] = mapped_column(Integer, nullable=False)


class Aviso(Base):
    """Temporizador o Recordatorio del Perfil, pendiente hasta que se entrega o se cancela."""

    __tablename__ = "avisos"
    __table_args__ = (Index("ix_avisos_estado_due_at", "estado", "due_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    perfil_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("perfiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tipo: Mapped[str] = mapped_column(String(16), nullable=False)
    texto: Mapped[str] = mapped_column(Text, nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    estado: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pendiente'")
    )
    entregado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
