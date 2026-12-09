"""agregar expediente.caratula (copia de la carátula de PUMA para el listado)

Revision ID: 012_expediente_caratula
Revises: 011_criterio_actuacion
Create Date: 2026-12-09 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "012_expediente_caratula"
down_revision: str | None = "011_criterio_actuacion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("expediente", sa.Column("caratula", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("expediente", "caratula")
