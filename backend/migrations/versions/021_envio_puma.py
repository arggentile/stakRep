"""tabla envio_puma: registro único de los envíos a PUMA

Revision ID: 021_envio_puma
Revises: 020_adjuntos
Create Date: 2026-12-14 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "021_envio_puma"
down_revision: str | None = "020_adjuntos"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDICES = (
    "operacion",
    "estado",
    "user_id",
    "id_expediente",
    "id_movimiento",
    "id_escrito",
    "id_expediente_puma",
    "request_id",
    "id_puma",
    "created_at",
)


def upgrade() -> None:
    op.create_table(
        "envio_puma",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("operacion", sa.String(length=50), nullable=False),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("id_expediente", sa.Integer(), nullable=True),
        sa.Column("id_movimiento", sa.Uuid(), nullable=True),
        sa.Column("id_escrito", sa.Integer(), nullable=True),
        sa.Column("id_expediente_puma", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("url", sa.String(length=2000), nullable=True),
        sa.Column("datos", postgresql.JSONB(), nullable=False),
        sa.Column("archivos", postgresql.JSONB(), nullable=True),
        sa.Column("respuesta", postgresql.JSONB(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("id_puma", sa.String(length=100), nullable=True),
        sa.Column("mensaje", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalizado_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["id_expediente"], ["expediente.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["id_movimiento"], ["movimientoexpediente.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["id_escrito"], ["escrito.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for columna in _INDICES:
        op.create_index(f"ix_envio_puma_{columna}", "envio_puma", [columna])


def downgrade() -> None:
    for columna in reversed(_INDICES):
        op.drop_index(f"ix_envio_puma_{columna}", table_name="envio_puma")
    op.drop_table("envio_puma")
