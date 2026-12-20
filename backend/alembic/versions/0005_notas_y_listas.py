"""Notas y Listas con elementos por Perfil

Revision ID: 0005_notas_y_listas
Revises: 0004_recuerdos
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_notas_y_listas"
down_revision: str | None = "0004_recuerdos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notas",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("perfil_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contenido", sa.Text(), nullable=False),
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
    )
    op.create_index("ix_notas_perfil_id", "notas", ["perfil_id"])

    op.create_table(
        "listas",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("perfil_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("nombre_normalizado", sa.String(length=240), nullable=False),
        sa.Column(
            "creada_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["perfil_id"], ["perfiles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("perfil_id", "nombre_normalizado", name="uq_listas_perfil_nombre"),
    )
    op.create_index("ix_listas_perfil_id", "listas", ["perfil_id"])

    op.create_table(
        "elementos_lista",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lista_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("hecho", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("posicion", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["lista_id"], ["listas.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_elementos_lista_lista_id", "elementos_lista", ["lista_id"])


def downgrade() -> None:
    op.drop_index("ix_elementos_lista_lista_id", table_name="elementos_lista")
    op.drop_table("elementos_lista")
    op.drop_index("ix_listas_perfil_id", table_name="listas")
    op.drop_table("listas")
    op.drop_index("ix_notas_perfil_id", table_name="notas")
    op.drop_table("notas")
