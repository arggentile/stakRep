"""agregar a movimientoexpediente id_secretaria (organismo de PUMA) y su descripción

Revision ID: 016_movimiento_secretaria
Revises: 015_movimiento_datos_escrito
Create Date: 2026-12-09 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "016_movimiento_secretaria"
down_revision: str | None = "015_movimiento_datos_escrito"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLA = "movimientoexpediente"


def upgrade() -> None:
    op.add_column(TABLA, sa.Column("id_secretaria", sa.Uuid(), nullable=True))
    op.add_column(TABLA, sa.Column("secretaria", sa.Text(), nullable=True))
    op.create_index("ix_movimientoexpediente_id_secretaria", TABLA, ["id_secretaria"])


def downgrade() -> None:
    op.drop_index("ix_movimientoexpediente_id_secretaria", table_name=TABLA)
    op.drop_column(TABLA, "secretaria")
    op.drop_column(TABLA, "id_secretaria")
