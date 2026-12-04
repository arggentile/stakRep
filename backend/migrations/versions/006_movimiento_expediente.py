"""agregar tablas estadomovimiento y movimientoexpediente

Revision ID: 006_movimiento_expediente
Revises: 005_user_is_admin
Create Date: 2026-12-04 15:45:21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "006_movimiento_expediente"
down_revision: str | None = "005_user_is_admin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "estadomovimiento",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("nombre", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre", name="estadomovimiento_nombre_key"),
    )
    op.create_table(
        "movimientoexpediente",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("id_expediente", sa.Integer(), nullable=False),
        sa.Column("id_estado", sa.Uuid(), nullable=False),
        sa.Column("descripcion", sa.String(length=2000), nullable=False),
        sa.Column("fecha_creacion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id_escrito", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["id_expediente"], ["expediente.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["id_estado"], ["estadomovimiento.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["id_escrito"], ["escrito.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_movimientoexpediente_id_expediente"),
        "movimientoexpediente",
        ["id_expediente"],
        unique=False,
    )
    op.create_index(
        op.f("ix_movimientoexpediente_id_estado"),
        "movimientoexpediente",
        ["id_estado"],
        unique=False,
    )
    # Único: un escrito se registra en un solo movimiento (uno a uno). Admite varios NULL.
    op.create_index(
        op.f("ix_movimientoexpediente_id_escrito"),
        "movimientoexpediente",
        ["id_escrito"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_movimientoexpediente_id_escrito"), table_name="movimientoexpediente")
    op.drop_index(op.f("ix_movimientoexpediente_id_estado"), table_name="movimientoexpediente")
    op.drop_index(op.f("ix_movimientoexpediente_id_expediente"), table_name="movimientoexpediente")
    op.drop_table("movimientoexpediente")
    op.drop_table("estadomovimiento")
