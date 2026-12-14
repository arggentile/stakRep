"""024_inserts_obj_pronunciamiento
Revision ID: 024_inserts_obj_pronunciamiento
Revises: 023_objeto_pronunciamiento
Create Date: 2026-12-14 12:55:00

"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "024_inserts_obj_pronunciamiento"
down_revision: str | None = "023_objeto_pronunciamiento"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOMBRE_TABLA = "objeto_pronunciamiento"  # Cambiar a "objeto_pronunciamiento" si fue typo
_COLUMNA_ID = "id"
_COLUMNA_NOMBRE = "descripcion"  # Cambiar a "descripcion" si fue typo
_COLUMNA_CREATED = "created_at"
_COLUMNA_UPDATED = "updated_at"

_OBJETOS = (
    (1, "Acción declarativa de certeza"),
    (2, "Acción directa de inconstitucionalidad"),
    (3, "Acción de Amparo"),
    (4, "Apelación"),
    (5, "Cuestión de competencia (Juzgados)"),
    (6, "Conflicto de poderes"),
    (7, "Contencioso administrativo"),
    (8, "Disciplinario"),
    (9, "Materia Electoral"),
    (10, "Habeas Corpus"),
    (11, "Habeas Data"),
    (12, "Mandamus-prohibimus"),
    (13, "Medida autosatisfactiva"),
    (14, "Medida cautelar"),
    (15, "Recurso casación"),
    (16, "Recurso inconstitucionalidad"),
    (17, "Recurso revisión"),
    (18, "Recurso inaplicabilidad de la ley"),
    (19, "Sanción disciplinaria"),
    (20, "Otro"),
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
