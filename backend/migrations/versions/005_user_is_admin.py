"""agregar user.is_admin

Revision ID: 005_user_is_admin
Revises: 004_user_id_persona_puma
Create Date: 2026-12-04 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "005_user_is_admin"
down_revision: str | None = "004_user_id_persona_puma"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # server_default para que los usuarios existentes queden en false.
    op.add_column(
        "user",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("user", "is_admin")
