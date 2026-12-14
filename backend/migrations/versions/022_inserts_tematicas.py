"""022_inserts_tematicas

Revision ID: 022_inserts_tematicas
Revises: 021_envio_puma
Create Date: 2026-12-14 11:39:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "022_inserts_tematicas"
down_revision: str | None = "021_envio_puma"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOMBRE_TABLA = "tematica"
_COLUMNA_ID = "id"
_COLUMNA_NOMBRE = "descripcion"

# Definimos pares de (id, descripcion)
_TEMATICAS = (
    (1, "Administrativo"),
    (2, "Ambiental"),
    (3, "Comunicación"),
    (4, "Educación/Ciencia/Tecnología"),
    (5, "Ejercicio profesional"),
    (6, "Infraestructura"),
    (7, "Laboral"),
    (8, "Partidario/Electoral"),
    (9, "Salud"),
    (10, "Seguridad"),
    (11, "Servicio penitenciario"),
    (12, "Vivienda"),
    (13, "Otro"),
)


def upgrade() -> None:
    tabla = sa.table(
        _NOMBRE_TABLA,
        sa.column(_COLUMNA_ID, sa.Integer()),
        sa.column(_COLUMNA_NOMBRE, sa.String()),
    )

    op.bulk_insert(
        tabla,
        [{_COLUMNA_ID: id_val, _COLUMNA_NOMBRE: desc} for id_val, desc in _TEMATICAS],
    )

    op.execute(
        f"SELECT setval(pg_get_serial_sequence('{_NOMBRE_TABLA}', '{_COLUMNA_ID}'), max({_COLUMNA_ID})) FROM {_NOMBRE_TABLA};"
    )


def downgrade() -> None:
    tabla = sa.table(
        _NOMBRE_TABLA,
        sa.column(_COLUMNA_ID, sa.Integer()),
        sa.column(_COLUMNA_NOMBRE, sa.String()),
    )

    ids = [id_val for id_val, _ in _TEMATICAS]
    op.execute(tabla.delete().where(tabla.c[_COLUMNA_ID].in_(ids)))
