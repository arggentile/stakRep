"""Paginación por limit/offset con el total en el header `X-Total-Count`.

El cuerpo sigue siendo la lista de filas (los clientes viejos no cambian); el front lee el total
del header para mostrar "Página N de M". El header está expuesto por CORS en `main.py`.
"""

from typing import Any

from fastapi import Response
from sqlalchemy import func
from sqlmodel import Session, select
from sqlmodel.sql.expression import SelectOfScalar

HEADER_TOTAL = "X-Total-Count"


def contar(session: Session, stmt: SelectOfScalar[Any]) -> int:
    """Cantidad de filas de `stmt` sin limit/offset (el orden no importa para contar)."""
    sub = stmt.order_by(None).limit(None).offset(None).subquery()
    return session.exec(select(func.count()).select_from(sub)).one()


def paginar[T](
    session: Session,
    stmt: SelectOfScalar[T],
    response: Response,
    *,
    limit: int,
    offset: int,
) -> list[T]:
    """Ejecuta `stmt` paginado y deja el total en `response`."""
    response.headers[HEADER_TOTAL] = str(contar(session, stmt))
    return list(session.exec(stmt.limit(limit).offset(offset)).all())
