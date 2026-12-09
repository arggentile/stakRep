"""Registro y borrado de las filas que crea una corrida de tests.

Los tests usan la DB de desarrollo. `Registro` escucha cada INSERT del ORM hecho en el proceso
de pytest (los requests del `TestClient` corren en el mismo proceso) y al final los borra, junto
con la carpeta de cada escrito. Lo que se cargue desde la UI mientras corren los tests va por
el uvicorn del contenedor, otro proceso: no se registra ni se borra.
"""

import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import Table, delete, event
from sqlalchemy.orm import Mapper
from sqlmodel import SQLModel

from app.config import settings
from app.db import engine
from app.models import Escrito


class Registro:
    def __init__(self) -> None:
        self.ids: dict[Table, set[Any]] = defaultdict(set)

    def _after_insert(self, mapper: Mapper, _conn: Any, target: Any) -> None:
        tabla = mapper.local_table
        if isinstance(tabla, Table) and len(tabla.primary_key.columns) == 1:
            self.ids[tabla].add(mapper.primary_key_from_instance(target)[0])

    def __enter__(self) -> "Registro":
        event.listen(Mapper, "after_insert", self._after_insert)
        return self

    def __exit__(self, *_: object) -> None:
        event.remove(Mapper, "after_insert", self._after_insert)

    def limpiar(self) -> None:
        """Borra lo registrado, hijos antes que padres (las FK RESTRICT lo exigen).

        Usa una conexión Core, no una Session: así no dispara el audit trail.
        """
        with engine.begin() as conn:
            for tabla in reversed(SQLModel.metadata.sorted_tables):
                ids = self.ids.get(tabla)
                if ids:
                    pk = next(iter(tabla.primary_key.columns))
                    conn.execute(delete(tabla).where(pk.in_(ids)))
        for escrito_id in self.ids.get(Escrito.__table__, ()):  # type: ignore[arg-type]
            shutil.rmtree(Path(settings.ESCRITOS_DIR) / str(escrito_id), ignore_errors=True)
        self.ids.clear()
