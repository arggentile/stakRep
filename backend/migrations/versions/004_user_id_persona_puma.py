"""agregar user.id_persona_puma

Revision ID: 004_user_id_persona_puma
Revises: 003_expediente
Create Date: 2026-12-04 15:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "004_user_id_persona_puma"
down_revision: str | None = "003_expediente"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user", sa.Column("id_persona_puma", sa.Uuid(), nullable=True))
    op.create_index(op.f("ix_user_id_persona_puma"), "user", ["id_persona_puma"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_id_persona_puma"), table_name="user")
    op.drop_column("user", "id_persona_puma")
