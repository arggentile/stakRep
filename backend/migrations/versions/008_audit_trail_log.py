"""agregar tablas audittrail (cambios de modelos) y auditlog (acciones de negocio)

Revision ID: 008_audit_trail_log
Revises: 007_audit_entry
Create Date: 2026-12-04 15:10:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "008_audit_trail_log"
down_revision: str | None = "007_audit_entry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audittrail",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=10), nullable=False),
        sa.Column("model", sa.String(length=50), nullable=False),
        sa.Column("model_id", sa.String(length=64), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audittrail_request_id"), "audittrail", ["request_id"], unique=False)
    op.create_index(op.f("ix_audittrail_created_at"), "audittrail", ["created_at"], unique=False)
    op.create_index(op.f("ix_audittrail_user_id"), "audittrail", ["user_id"], unique=False)
    # Historial de un objeto: WHERE model = 'escrito' AND model_id = '12'.
    op.create_index("ix_audittrail_model_model_id", "audittrail", ["model", "model_id"])

    op.create_table(
        "auditlog",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("model", sa.String(length=50), nullable=True),
        sa.Column("model_id", sa.String(length=64), nullable=True),
        sa.Column("data", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_auditlog_request_id"), "auditlog", ["request_id"], unique=False)
    op.create_index(op.f("ix_auditlog_created_at"), "auditlog", ["created_at"], unique=False)
    op.create_index(op.f("ix_auditlog_user_id"), "auditlog", ["user_id"], unique=False)
    op.create_index(op.f("ix_auditlog_action"), "auditlog", ["action"], unique=False)
    op.create_index("ix_auditlog_model_model_id", "auditlog", ["model", "model_id"])


def downgrade() -> None:
    op.drop_index("ix_auditlog_model_model_id", table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_action"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_user_id"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_created_at"), table_name="auditlog")
    op.drop_index(op.f("ix_auditlog_request_id"), table_name="auditlog")
    op.drop_table("auditlog")
    op.drop_index("ix_audittrail_model_model_id", table_name="audittrail")
    op.drop_index(op.f("ix_audittrail_user_id"), table_name="audittrail")
    op.drop_index(op.f("ix_audittrail_created_at"), table_name="audittrail")
    op.drop_index(op.f("ix_audittrail_request_id"), table_name="audittrail")
    op.drop_table("audittrail")
