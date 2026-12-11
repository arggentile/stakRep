"""adjuntos de expedientes y movimientos: tablas expediente_adjunto y movimiento_adjunto

Revision ID: 020_adjuntos
Revises: 019_quitar_blog
Create Date: 2026-12-11 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "020_adjuntos"
down_revision: str | None = "019_quitar_blog"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "expediente_adjunto",
        sa.Column("id_attachment", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("id_expediente", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["id_attachment"], ["attachment.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["id_expediente"], ["expediente.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id_attachment"),
    )
    op.create_index("ix_expediente_adjunto_id_expediente", "expediente_adjunto", ["id_expediente"])

    op.create_table(
        "movimiento_adjunto",
        sa.Column("id_attachment", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("id_movimiento", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["id_attachment"], ["attachment.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["id_movimiento"], ["movimientoexpediente.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id_attachment"),
    )
    op.create_index("ix_movimiento_adjunto_id_movimiento", "movimiento_adjunto", ["id_movimiento"])


def downgrade() -> None:
    op.drop_index("ix_movimiento_adjunto_id_movimiento", table_name="movimiento_adjunto")
    op.drop_table("movimiento_adjunto")
    op.drop_index("ix_expediente_adjunto_id_expediente", table_name="expediente_adjunto")
    op.drop_table("expediente_adjunto")
