"""agregar tabla criterio_actuacion (catálogo de criterios de actuación)

Revision ID: 011_criterio_actuacion
Revises: 010_tematica
Create Date: 2026-12-09 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "011_criterio_actuacion"
down_revision: str | None = "010_tematica"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "criterio_actuacion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("descripcion", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("descripcion", name="criterio_actuacion_descripcion_key"),
    )


def downgrade() -> None:
    op.drop_table("criterio_actuacion")
