"""quitar el blog: borra las tablas post, comment y category, y las columnas post_id de
attachment (queda como tabla suelta) y escrito

Revision ID: 019_quitar_blog
Revises: 018_dictamen
Create Date: 2026-12-11 12:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "019_quitar_blog"
down_revision: str | None = "018_dictamen"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_index("ix_escrito_post_id", table_name="escrito")
    op.drop_constraint("escrito_post_id_fkey", "escrito", type_="foreignkey")
    op.drop_column("escrito", "post_id")

    op.drop_index("ix_attachment_post_id", table_name="attachment")
    op.drop_constraint("attachment_post_id_fkey", "attachment", type_="foreignkey")
    op.drop_column("attachment", "post_id")

    op.drop_table("comment")
    op.drop_table("post")
    op.drop_table("category")


def downgrade() -> None:
    """Recrea las tablas vacías: los datos borrados no vuelven. `attachment.post_id` vuelve
    nullable porque los adjuntos subidos después no tienen post."""
    op.create_table(
        "category",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sqlmodel.AutoString(), nullable=False, unique=True),
        sa.Column("slug", sqlmodel.AutoString(), nullable=False, unique=True),
    )
    op.create_index("ix_category_slug", "category", ["slug"], unique=True)

    op.create_table(
        "post",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sqlmodel.AutoString(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "author_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "category_id",
            sa.Integer(),
            sa.ForeignKey("category.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_post_author_id", "post", ["author_id"])
    op.create_index("ix_post_category_id", "post", ["category_id"])

    op.create_table(
        "comment",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "post_id", sa.Integer(), sa.ForeignKey("post.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "author_id", sa.Integer(), sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_comment_post_id", "comment", ["post_id"])

    op.add_column("attachment", sa.Column("post_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "attachment_post_id_fkey", "attachment", "post", ["post_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_attachment_post_id", "attachment", ["post_id"])

    op.add_column("escrito", sa.Column("post_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "escrito_post_id_fkey", "escrito", "post", ["post_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index("ix_escrito_post_id", "escrito", ["post_id"])
