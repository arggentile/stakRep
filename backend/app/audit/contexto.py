"""Contexto de auditoría del request en curso (request_id y usuario).

El middleware crea un `ContextoAudit` por request y lo deja en un ContextVar. Las dependencias
síncronas (como `get_current_user`) corren en un threadpool con una *copia* del contexto:
reasignar el ContextVar ahí no se vería afuera, pero mutar el objeto sí. Por eso se guarda un
objeto mutable y nunca se reasigna la variable fuera del middleware.
"""

import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass
class ContextoAudit:
    request_id: uuid.UUID = field(default_factory=uuid.uuid4)
    user_id: int | None = None


_contexto: ContextVar[ContextoAudit | None] = ContextVar("audit_contexto", default=None)


def contexto_actual() -> ContextoAudit | None:
    """Contexto del request en curso; None fuera de un request (CLI, tests directos)."""
    return _contexto.get()


def registrar_usuario(user_id: int) -> None:
    ctx = _contexto.get()
    if ctx is not None:
        ctx.user_id = user_id
