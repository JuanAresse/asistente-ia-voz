"""Conversaciones y Turnos

Revision ID: 0002_conversaciones_turnos
Revises: 0001_perfil_inicial
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_conversaciones_turnos"
down_revision: str | None = "0001_perfil_inicial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversaciones",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("perfil_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("titulo", sa.String(length=120), nullable=False),
        sa.Column("idioma", sa.String(length=8), nullable=False, server_default="es"),
        sa.Column("resumen", sa.Text(), nullable=True),
        sa.Column(
            "creada_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "actualizada_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["perfil_id"], ["perfiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversaciones_perfil_id", "conversaciones", ["perfil_id"])

    op.create_table(
        "turnos",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversacion_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("texto_usuario", sa.Text(), nullable=False, server_default=""),
        sa.Column("texto_asistente", sa.Text(), nullable=False, server_default=""),
        sa.Column("estado", sa.String(length=16), nullable=False),
        sa.Column(
            "herramientas",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["conversacion_id"], ["conversaciones.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversacion_id", "orden", name="uq_turnos_conversacion_orden"),
    )
    op.create_index("ix_turnos_conversacion_id", "turnos", ["conversacion_id"])


def downgrade() -> None:
    op.drop_index("ix_turnos_conversacion_id", table_name="turnos")
    op.drop_table("turnos")
    op.drop_index("ix_conversaciones_perfil_id", table_name="conversaciones")
    op.drop_table("conversaciones")
