"""agregar tablas escrito y escrito_evento

Revision ID: 002_escritos
Revises: 001_initial
Create Date: 2026-12-02 00:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "002_escritos"
down_revision: Union[str, None] = "001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "escrito",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "post_id",
            sa.Integer(),
            sa.ForeignKey("post.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
        sa.Column("tipo", sqlmodel.AutoString(), nullable=False),
        sa.Column("referencia", sqlmodel.AutoString(), nullable=False),
        sa.Column("asunto", sqlmodel.AutoString(), nullable=False),
        sa.Column("destinatario", sqlmodel.AutoString(), nullable=False),
        sa.Column("estado", sqlmodel.AutoString(), nullable=False, server_default="borrador"),
        sa.Column("doc_key", sqlmodel.AutoString(), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sesion_activa", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("guardado_nonce", sqlmodel.AutoString(), nullable=True),
        sa.Column("guardado_nonce_ok", sqlmodel.AutoString(), nullable=True),
        sa.Column("finalizar_pendiente", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalizado_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "escritoevento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "escrito_id",
            sa.Integer(),
            sa.ForeignKey("escrito.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("momento", sa.DateTime(timezone=True), nullable=False),
        sa.Column("origen", sqlmodel.AutoString(), nullable=False),
        sa.Column("status", sa.Integer(), nullable=True),
        sa.Column("detalle", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("escritoevento")
    op.drop_table("escrito")
