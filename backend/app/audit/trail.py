"""Audit trail: graba en `audittrail` cada alta, modificación y baja hecha por el ORM.

Es el equivalente de `AuditTrailBehavior` de Yii2Audit, pero con un listener global de
`after_flush` en vez de un behavior por modelo. En `after_flush` los objetos nuevos ya tienen PK
y el historial de atributos todavía está disponible; el trail se inserta por la misma conexión,
así que queda en la misma transacción que el cambio (si hay rollback, no queda nada).

Lo que NO ve: updates/deletes masivos (`session.exec(update(...))`) ni los borrados en cascada
que hace Postgres por su cuenta (`ondelete="CASCADE"` con `passive_deletes`).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import event, insert
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session as SASession
from sqlalchemy.orm import UOWTransaction
from sqlmodel import Session

from app.audit.contexto import contexto_actual
from app.config import settings
from app.models import AuditTrail, utcnow

# Tablas que no se auditan: las propias y las que ya son un log.
TABLAS_EXCLUIDAS = {"auditentry", "audittrail", "auditlog", "auditcurl", "escritoevento"}
# Se registra que cambiaron, pero no el valor.
CAMPOS_OCULTOS = {"password_hash", "guardado_nonce", "guardado_nonce_ok", "doc_key"}
# Cambian en cada modificación y no aportan: el trail ya tiene su created_at.
CAMPOS_IGNORADOS = {"updated_at"}
OCULTO = "***"


def a_json(valor: Any) -> Any:
    """Convierte un valor de columna a algo que entre en JSONB."""
    if valor is None or isinstance(valor, bool | int | float | str):
        return valor
    if isinstance(valor, datetime | date):
        return valor.isoformat()
    if isinstance(valor, uuid.UUID | Decimal):
        return str(valor)
    if isinstance(valor, dict):
        return {str(k): a_json(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [a_json(v) for v in valor]
    return str(valor)


def tabla_y_pk(obj: Any) -> tuple[str, str | None]:
    """Tabla y PK como string ("12", un UUID, "a-b" si es compuesta); None si todavía no tiene."""
    estado = sa_inspect(obj)
    mapper = estado.mapper
    partes = [estado.dict.get(mapper.get_property_by_column(c).key) for c in mapper.primary_key]
    pk = None if None in partes else "-".join(str(p) for p in partes)
    return mapper.local_table.name, pk


def _cambios(obj: Any, accion: str) -> dict[str, list[Any]]:
    estado = sa_inspect(obj)
    cambios: dict[str, list[Any]] = {}
    for attr in estado.mapper.column_attrs:
        campo = attr.key
        if campo in CAMPOS_IGNORADOS:
            continue
        if accion == "update":
            historia = estado.attrs[campo].history
            if not historia.has_changes():
                continue
            viejo = historia.deleted[0] if historia.deleted else None
            nuevo = historia.added[0] if historia.added else None
            if viejo == nuevo:
                continue
        else:
            # estado.dict y no getattr: no dispara un SELECT de un atributo expirado.
            valor = estado.dict.get(campo)
            viejo, nuevo = (None, valor) if accion == "create" else (valor, None)
        if campo in CAMPOS_OCULTOS:
            viejo = OCULTO if viejo is not None else None
            nuevo = OCULTO if nuevo is not None else None
        cambios[campo] = [a_json(viejo), a_json(nuevo)]
    return cambios


def _after_flush(session: SASession, _flush_context: UOWTransaction) -> None:
    if not settings.AUDIT_CAMBIOS:
        return
    ctx = contexto_actual()
    ahora = utcnow()
    filas: list[dict[str, Any]] = []
    for accion, objetos in (
        ("create", session.new),
        ("update", session.dirty),
        ("delete", session.deleted),
    ):
        for obj in objetos:
            tabla, pk = tabla_y_pk(obj)
            if tabla in TABLAS_EXCLUIDAS:
                continue
            cambios = _cambios(obj, accion)
            if accion == "update" and not cambios:
                continue  # dirty sin cambios reales (p. ej. solo relaciones o updated_at)
            filas.append(
                {
                    "request_id": ctx.request_id if ctx else None,
                    "user_id": ctx.user_id if ctx else None,
                    "created_at": ahora,
                    "action": accion,
                    "model": tabla,
                    "model_id": pk or "",
                    "changes": cambios,
                }
            )
    if filas:
        session.connection().execute(insert(AuditTrail.__table__), filas)


def activar_trail() -> None:
    """Registra el listener (idempotente). Se llama una vez desde `main.py`."""
    if not event.contains(Session, "after_flush", _after_flush):
        event.listen(Session, "after_flush", _after_flush)
