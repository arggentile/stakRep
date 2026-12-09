"""agregar a expediente copias de numero_expediente, estado_expediente y tipo_proceso de PUMA

Revision ID: 014_expediente_datos_puma
Revises: 013_expediente_asignacion
Create Date: 2026-12-09 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "014_expediente_datos_puma"
down_revision: str | None = "013_expediente_asignacion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNAS = ("numero_expediente", "estado_expediente", "tipo_proceso")


def upgrade() -> None:
    for columna in COLUMNAS:
        op.add_column("expediente", sa.Column(columna, sa.Text(), nullable=True))


def downgrade() -> None:
    for columna in reversed(COLUMNAS):
        op.drop_column("expediente", columna)
