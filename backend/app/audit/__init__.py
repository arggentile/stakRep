"""Auditoría, al estilo Yii2Audit.

- Entry (`middleware.py`): un registro por request que escribe.
- Trail (`trail.py`): valor viejo y nuevo de cada campo que cambia vía ORM.
- Log (`audit()`): acciones de negocio con nombre, p. ej. "escrito.finalized".
"""

from typing import Any

from sqlmodel import Session

from app.audit.contexto import contexto_actual
from app.audit.trail import a_json, tabla_y_pk
from app.config import settings
from app.models import AuditLog


def audit(session: Session, action: str, obj: Any | None = None, **data: Any) -> None:
    """Agrega un AuditLog a la sesión: se graba con el próximo commit del que llama.

    `action` sigue la convención "<recurso>.<verbo en pasado>" (dictamen.created, auth.login.failed).
    Si `obj` todavía no tiene PK, se hace flush para obtenerla.
    """
    if not settings.AUDIT_CAMBIOS:
        return
    model = model_id = None
    if obj is not None:
        model, model_id = tabla_y_pk(obj)
        if model_id is None:
            session.flush()
            model, model_id = tabla_y_pk(obj)
    ctx = contexto_actual()
    session.add(
        AuditLog(
            request_id=ctx.request_id if ctx else None,
            user_id=ctx.user_id if ctx else None,
            action=action,
            model=model,
            model_id=model_id,
            data=a_json(data) or None,
        )
    )
