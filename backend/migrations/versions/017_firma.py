"""tablas de firma digital de PDF (port de syncfirma): carpeta_firma, carpeta_firma_documento,
firma_escrito y firma_limite

Revision ID: 017_firma
Revises: 016_movimiento_secretaria
Create Date: 2026-12-10 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "017_firma"
down_revision: str | None = "016_movimiento_secretaria"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _certificado() -> list[sa.Column]:
    return [
        sa.Column("certificado_cn", sa.Text(), nullable=True),
        sa.Column("certificado_serial", sa.String(200), nullable=True),
        sa.Column("certificado_emisor", sa.Text(), nullable=True),
        sa.Column("certificado_huella", sa.String(200), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "carpeta_firma",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=True),
        sa.Column("token_jti", sa.String(64), nullable=True),
        sa.Column("token_revocado", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_certificado(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_carpeta_firma_user_id", "carpeta_firma", ["user_id"])

    op.create_table(
        "carpeta_firma_documento",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "carpeta_id",
            sa.Uuid(),
            sa.ForeignKey("carpeta_firma.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "escrito_id",
            sa.Integer(),
            sa.ForeignKey("escrito.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("estado", sa.String(20), nullable=False, server_default="pendiente"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("firmado_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("carpeta_id", "escrito_id", name="uq_carpeta_firma_documento"),
    )
    op.create_index(
        "ix_carpeta_firma_documento_carpeta_id", "carpeta_firma_documento", ["carpeta_id"]
    )
    op.create_index(
        "ix_carpeta_firma_documento_escrito_id", "carpeta_firma_documento", ["escrito_id"]
    )

    op.create_table(
        "firma_escrito",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "escrito_id",
            sa.Integer(),
            sa.ForeignKey("escrito.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "carpeta_id",
            sa.Uuid(),
            sa.ForeignKey("carpeta_firma.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("archivo", sa.String(255), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("tamanio", sa.Integer(), nullable=False),
        *_certificado(),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_firma_escrito_escrito_id", "firma_escrito", ["escrito_id"])
    op.create_index("ix_firma_escrito_carpeta_id", "firma_escrito", ["carpeta_id"])
    op.create_index("ix_firma_escrito_user_id", "firma_escrito", ["user_id"])

    op.create_table(
        "firma_limite",
        sa.Column("clave", sa.String(64), primary_key=True),
        sa.Column("ventana", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cantidad", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("firma_limite")
    op.drop_table("firma_escrito")
    op.drop_table("carpeta_firma_documento")
    op.drop_table("carpeta_firma")
