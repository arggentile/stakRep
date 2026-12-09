"""agregar expediente.id_persona_asignada (FK user) y expediente.id_secretaria (UUID de PUMA)

Revision ID: 013_expediente_asignacion
Revises: 012_expediente_caratula
Create Date: 2026-12-09 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "013_expediente_asignacion"
down_revision: str | None = "012_expediente_caratula"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("expediente", sa.Column("id_persona_asignada", sa.Integer(), nullable=True))
    op.add_column("expediente", sa.Column("id_secretaria", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "expediente_id_persona_asignada_fkey",
        "expediente",
        "user",
        ["id_persona_asignada"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_expediente_id_persona_asignada", "expediente", ["id_persona_asignada"])
    op.create_index("ix_expediente_id_secretaria", "expediente", ["id_secretaria"])


def downgrade() -> None:
    op.drop_index("ix_expediente_id_secretaria", table_name="expediente")
    op.drop_index("ix_expediente_id_persona_asignada", table_name="expediente")
    op.drop_constraint("expediente_id_persona_asignada_fkey", "expediente", type_="foreignkey")
    op.drop_column("expediente", "id_secretaria")
    op.drop_column("expediente", "id_persona_asignada")
