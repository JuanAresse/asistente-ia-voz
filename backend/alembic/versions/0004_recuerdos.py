"""Recuerdos con embedding pgvector por Perfil

Revision ID: 0004_recuerdos
Revises: 0003_resumen_hasta_orden
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_recuerdos"
down_revision: str | None = "0003_resumen_hasta_orden"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recuerdos",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("perfil_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contenido", sa.Text(), nullable=False),
        sa.Column("contenido_normalizado", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(), nullable=True),
        sa.Column("critico", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("origen_turno_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["perfil_id"], ["perfiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "perfil_id", "contenido_normalizado", name="uq_recuerdos_perfil_contenido"
        ),
    )
    op.create_index("ix_recuerdos_perfil_id", "recuerdos", ["perfil_id"])


def downgrade() -> None:
    op.drop_index("ix_recuerdos_perfil_id", table_name="recuerdos")
    op.drop_table("recuerdos")
