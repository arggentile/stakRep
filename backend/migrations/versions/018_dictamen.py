"""tabla dictamen: número de dictamen (nro/año único) de un escrito finalizado, uno a uno

Revision ID: 018_dictamen
Revises: 017_firma
Create Date: 2026-12-11 11:56:09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "018_dictamen"
down_revision: str | None = "017_firma"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "dictamen",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("anio", sa.Integer(), nullable=False),
        sa.Column("nro_dictamen", sa.Integer(), nullable=False),
        sa.Column("id_escrito", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["id_escrito"], ["escrito.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("anio", "nro_dictamen", name="uq_dictamen_anio_nro"),
    )
    op.create_index("ix_dictamen_id_escrito", "dictamen", ["id_escrito"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_dictamen_id_escrito", table_name="dictamen")
    op.drop_table("dictamen")
