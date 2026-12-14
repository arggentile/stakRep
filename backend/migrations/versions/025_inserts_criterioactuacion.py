"""025_inserts_criterioactuacion
Revision ID: 025_inserts_criterioactuacion
Revises: 024_inserts_obj_pronunciamiento
Create Date: 2026-12-14 12:55:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "025_inserts_criterioactuacion"
down_revision: str | None = "024_inserts_obj_pronunciamiento"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOMBRE_TABLA = "criterio_actuacion"  # Cambiar a "objeto_pronunciamiento" si fue typo
_COLUMNA_ID = "id"
_COLUMNA_NOMBRE = "descripcion"  # Cambiar a "descripcion" si fue typo
_COLUMNA_CREATED = "created_at"
_COLUMNA_UPDATED = "updated_at"

_OBJETOS = (
    (1, "Ratifica criterio"),
    (2, "Rectifica criterio"),
    (3, "Criterio novedoso"),
    (4, "STJ no comparte criterio PG (ninguno)"),
    (5, "STJ no comparte criterio PG (ninguno-se mantiene criterio propio)"),
    (6, "STJ comparte criterio PG (la minoría)"),
    (7, "STJ comparte criterio PG (la mayoría)"),
    (8, "STJ comparte criterio PG (todos)"),
)


def upgrade() -> None:
    tabla = sa.table(
        _NOMBRE_TABLA,
        sa.column(_COLUMNA_ID, sa.Integer()),
        sa.column(_COLUMNA_NOMBRE, sa.String()),
        sa.column(_COLUMNA_CREATED, sa.DateTime(timezone=True)),
        sa.column(_COLUMNA_UPDATED, sa.DateTime(timezone=True)),
    )

    ahora = datetime.now(UTC)

    op.bulk_insert(
        tabla,
        [
            {
                _COLUMNA_ID: id_val,
                _COLUMNA_NOMBRE: desc,
                _COLUMNA_CREATED: ahora,
                _COLUMNA_UPDATED: ahora,
            }
            for id_val, desc in _OBJETOS
        ],
    )

    op.execute(
        f"SELECT setval(pg_get_serial_sequence('{_NOMBRE_TABLA}', '{_COLUMNA_ID}'), max({_COLUMNA_ID})) FROM {_NOMBRE_TABLA};"
    )


def downgrade() -> None:
    tabla = sa.table(
        _NOMBRE_TABLA,
        sa.column(_COLUMNA_ID, sa.Integer()),
    )

    ids = [id_val for id_val, _ in _OBJETOS]
    op.execute(tabla.delete().where(tabla.c[_COLUMNA_ID].in_(ids)))
