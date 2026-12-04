"""agregar tabla auditentry (un registro por request que escribe)

Revision ID: 007_audit_entry
Revises: 006_movimiento_expediente
Create Date: 2026-12-04 14:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "007_audit_entry"
down_revision: str | None = "006_movimiento_expediente"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "auditentry",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("route", sa.String(length=200), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("ip", sa.String(length=45), nullable=True),
        sa.Column("user_agent", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_auditentry_request_id"), "auditentry", ["request_id"], unique=True)
    # created_at: orden del listado y purga por antigüedad.
    op.create_index(op.f("ix_auditentry_created_at"), "auditentry", ["created_at"], unique=False)
    op.create_index(op.f("ix_auditentry_user_id"), "auditentry", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_auditentry_user_id"), table_name="auditentry")
    op.drop_index(op.f("ix_auditentry_created_at"), table_name="auditentry")
    op.drop_index(op.f("ix_auditentry_request_id"), table_name="auditentry")
    op.drop_table("auditentry")
