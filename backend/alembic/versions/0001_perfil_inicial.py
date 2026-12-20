"""Perfil anónimo y extensión pgvector

Revision ID: 0001_perfil_inicial
Revises:
Create Date: 2026-12-19

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_perfil_inicial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "perfiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idioma_preferido", sa.String(length=8), nullable=False, server_default="es"),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("perfiles")
