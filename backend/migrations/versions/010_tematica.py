"""agregar tabla tematica (catálogo de temáticas)

Revision ID: 010_tematica
Revises: 009_audit_curl
Create Date: 2026-12-09 13:24:48
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "010_tematica"
down_revision: str | None = "009_audit_curl"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tematica",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("descripcion", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("descripcion", name="tematica_descripcion_key"),
    )


def downgrade() -> None:
    op.drop_table("tematica")
