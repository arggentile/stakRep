"""movimientoexpediente: objeto de pronunciamiento, temática y criterio de actuación

Revision ID: 026_movimiento_catalogos
Revises: 025_inserts_criterioactuacion
Create Date: 2026-12-14 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "026_movimiento_catalogos"
down_revision: str | None = "025_inserts_criterioactuacion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (columna, tabla referenciada). Opcionales; RESTRICT: no se borra un ítem de catálogo en uso.
_COLUMNAS = (
    ("id_objeto_pronunciamiento", "objeto_pronunciamiento"),
    ("id_tematica", "tematica"),
    ("id_criterio_actuacion", "criterio_actuacion"),
)


def upgrade() -> None:
    for columna, tabla in _COLUMNAS:
        op.add_column("movimientoexpediente", sa.Column(columna, sa.Integer(), nullable=True))
        op.create_index(f"ix_movimientoexpediente_{columna}", "movimientoexpediente", [columna])
        op.create_foreign_key(
            f"movimientoexpediente_{columna}_fkey",
            "movimientoexpediente",
            tabla,
            [columna],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    for columna, _tabla in reversed(_COLUMNAS):
        op.drop_constraint(
            f"movimientoexpediente_{columna}_fkey", "movimientoexpediente", type_="foreignkey"
        )
        op.drop_index(f"ix_movimientoexpediente_{columna}", table_name="movimientoexpediente")
        op.drop_column("movimientoexpediente", columna)
