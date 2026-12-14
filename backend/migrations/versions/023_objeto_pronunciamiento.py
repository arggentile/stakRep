"""agregar tabla objeto_pronunciamiento (catálogo de objetos de pronunciamiento)

Revision ID: 023_objeto_pronunciamiento
Revises: 022_seed_tematica
Create Date: 2026-12-14 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "023_objeto_pronunciamiento"
down_revision: str | None = "022_inserts_tematicas"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "objeto_pronunciamiento",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("descripcion", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("descripcion", name="objeto_pronunciamiento_descripcion_key"),
    )


def downgrade() -> None:
    op.drop_table("objeto_pronunciamiento")
