"""Middleware ASGI que graba un `AuditEntry` por cada request que escribe o que llamó a un
servicio externo, junto con esos llamados (`AuditCurl`).

ASGI puro y no `BaseHTTPMiddleware`: este último corre el endpoint en otra tarea y complica la
propagación del contexto. La escritura en la DB va en un thread (la sesión es síncrona) y si
falla solo se loguea: la auditoría nunca rompe el request.
"""

import logging
import time

import anyio
from sqlmodel import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.audit.contexto import ContextoAudit, _contexto
from app.config import settings
from app.db import engine
from app.models import AuditCurl, AuditEntry

logger = logging.getLogger(__name__)


class AuditMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        ctx = ContextoAudit()
        token = _contexto.set(ctx)
        status_code = 500  # si la app explota antes de responder
        inicio = time.perf_counter()

        async def send_con_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_con_status)
        finally:
            _contexto.reset(token)
            # Un GET que consultó PUMA también se graba: sin el entry no hay dónde colgar
            # sus llamados.
            if settings.AUDIT_REQUESTS and (
                scope["method"] in settings.AUDIT_METODOS or ctx.llamadas
            ):
                entry = _armar_entry(scope, ctx, status_code, inicio)
                for llamado in ctx.llamadas:
                    llamado.user_id = ctx.user_id
                # shield: si el cliente cortó la conexión, igual se graba.
                with anyio.CancelScope(shield=True):
                    await anyio.to_thread.run_sync(_guardar, entry, ctx.llamadas)


def _armar_entry(scope: Scope, ctx: ContextoAudit, status_code: int, inicio: float) -> AuditEntry:
    headers = dict(scope.get("headers") or [])
    user_agent = headers.get(b"user-agent", b"").decode("latin-1")[:300] or None
    cliente = scope.get("client")
    # Starlette deja la ruta que matcheó en el scope (no existe si dio 404 por ruta inexistente).
    ruta = scope.get("route")
    return AuditEntry(
        request_id=ctx.request_id,
        user_id=ctx.user_id,
        method=scope["method"],
        path=scope["path"][:500],
        route=getattr(ruta, "path", None),
        status_code=status_code,
        duration_ms=round((time.perf_counter() - inicio) * 1000),
        ip=cliente[0] if cliente else None,
        user_agent=user_agent,
    )


def _guardar(entry: AuditEntry, llamadas: list[AuditCurl] | None = None) -> None:
    try:
        with Session(engine) as session:
            session.add(entry)
            session.add_all(llamadas or [])
            session.commit()
    except Exception:
        logger.exception("No se pudo grabar el AuditEntry %s", entry.request_id)
