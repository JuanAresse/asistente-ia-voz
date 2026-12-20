"""Resumen rodante: hasta qué orden de Turno está resumido

Revision ID: 0003_resumen_hasta_orden
Revises: 0002_conversaciones_turnos
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_resumen_hasta_orden"
down_revision: str | None = "0002_conversaciones_turnos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("conversaciones", sa.Column("resumen_hasta_orden", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversaciones", "resumen_hasta_orden")
