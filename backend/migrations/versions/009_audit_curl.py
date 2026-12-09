"""agregar tabla auditcurl (llamados a servicios externos con request y respuesta)

Revision ID: 009_audit_curl
Revises: 008_audit_trail_log
Create Date: 2026-12-09 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "009_audit_curl"
down_revision: str | None = "008_audit_trail_log"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "auditcurl",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("servicio", sa.String(length=30), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("url", sa.String(length=2000), nullable=False),
        sa.Column("request_headers", postgresql.JSONB(), nullable=False),
        sa.Column("request_body", sa.Text(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("response_headers", postgresql.JSONB(), nullable=True),
        sa.Column("response_body", sa.Text(), nullable=True),
        sa.Column("response_size", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_auditcurl_request_id"), "auditcurl", ["request_id"], unique=False)
    op.create_index(op.f("ix_auditcurl_created_at"), "auditcurl", ["created_at"], unique=False)
    op.create_index(op.f("ix_auditcurl_user_id"), "auditcurl", ["user_id"], unique=False)
    op.create_index(op.f("ix_auditcurl_servicio"), "auditcurl", ["servicio"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_auditcurl_servicio"), table_name="auditcurl")
    op.drop_index(op.f("ix_auditcurl_user_id"), table_name="auditcurl")
    op.drop_index(op.f("ix_auditcurl_created_at"), table_name="auditcurl")
    op.drop_index(op.f("ix_auditcurl_request_id"), table_name="auditcurl")
    op.drop_table("auditcurl")
