"""Avisos (Temporizadores y Recordatorios) por Perfil

Revision ID: 0006_avisos
Revises: 0005_notas_y_listas
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_avisos"
down_revision: str | None = "0005_notas_y_listas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "avisos",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("perfil_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("tipo", sa.String(length=16), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "estado",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'pendiente'"),
        ),
        sa.Column("entregado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["perfil_id"], ["perfiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_avisos_perfil_id", "avisos", ["perfil_id"])
    op.create_index("ix_avisos_estado_due_at", "avisos", ["estado", "due_at"])


def downgrade() -> None:
    op.drop_index("ix_avisos_estado_due_at", table_name="avisos")
    op.drop_index("ix_avisos_perfil_id", table_name="avisos")
    op.drop_table("avisos")
