"""agregar tabla expediente

Revision ID: 003_expediente
Revises: 002_escritos
Create Date: 2026-12-04 12:42:15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "003_expediente"
down_revision: str | None = "002_escritos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "expediente",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("id_expediente_puma", sa.Uuid(), nullable=False),
        sa.Column("fecha_creacion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_expediente_id_expediente_puma"),
        "expediente",
        ["id_expediente_puma"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_expediente_id_expediente_puma"), table_name="expediente")
    op.drop_table("expediente")
