"""agregar a movimientoexpediente tipo_escrito, asunto e id_destinatario (FK user)

Revision ID: 015_movimiento_datos_escrito
Revises: 014_expediente_datos_puma
Create Date: 2026-12-09 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "015_movimiento_datos_escrito"
down_revision: str | None = "014_expediente_datos_puma"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLA = "movimientoexpediente"


def upgrade() -> None:
    op.add_column(TABLA, sa.Column("tipo_escrito", sqlmodel.AutoString(length=20), nullable=True))
    op.add_column(TABLA, sa.Column("asunto", sqlmodel.AutoString(length=200), nullable=True))
    op.add_column(TABLA, sa.Column("id_destinatario", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "movimientoexpediente_id_destinatario_fkey",
        TABLA,
        "user",
        ["id_destinatario"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_movimientoexpediente_id_destinatario", TABLA, ["id_destinatario"])

    # Movimientos que ya tienen escrito: se copian tipo y asunto. El destinatario del escrito
    # es texto libre y no se puede mapear a un usuario: queda NULL.
    op.execute(
        """
        UPDATE movimientoexpediente m
        SET tipo_escrito = e.tipo, asunto = e.asunto
        FROM escrito e
        WHERE m.id_escrito = e.id
        """
    )


def downgrade() -> None:
    op.drop_index("ix_movimientoexpediente_id_destinatario", table_name=TABLA)
    op.drop_constraint("movimientoexpediente_id_destinatario_fkey", TABLA, type_="foreignkey")
    op.drop_column(TABLA, "id_destinatario")
    op.drop_column(TABLA, "asunto")
    op.drop_column(TABLA, "tipo_escrito")
