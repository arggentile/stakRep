"""Llamados a servicios externos: el panel "Curl" de Yii2Audit.

`ClienteAuditado` es un `httpx.AsyncClient` que, por cada request que manda, arma un
`AuditCurl` con la URL, los headers y el body enviados, y el status, los headers y el body
recibidos (o el error, si no hubo respuesta). No escribe en la DB: deja el registro en el
contexto del request en curso y el middleware lo graba junto con el `AuditEntry`. Fuera de un
request (CLI, healthchecks del lifespan) no registra nada.

Antes de guardar se enmascaran apikey, tokens JWT, firmas HMAC, passwords y los headers de
autenticación. Los bodies binarios (.docx) no se guardan, solo su tamaño.
"""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

from app.audit.contexto import contexto_actual
from app.config import settings
from app.models import AuditCurl, utcnow

OCULTO = "***"
_CLAVES = r"apikey|api_key|token|firma|password|secret"
# `apikey=...` en URLs, bodies form-urlencoded o URLs dentro de un JSON.
_QUERY_RE = re.compile(rf"(?<![\w-])((?:{_CLAVES})=)[^&\s\"'#]*", re.I)
# `"token": "..."` en un JSON.
_JSON_RE = re.compile(rf"(\"(?:{_CLAVES})\"\s*:\s*)\"(?:[^\"\\]|\\.)*\"", re.I)
_HEADERS_OCULTOS = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}
_TIPOS_TEXTO = ("json", "text/", "xml", "x-www-form-urlencoded", "javascript")


def ocultar(texto: str) -> str:
    """Enmascara credenciales en una URL o en un body de texto."""
    return _JSON_RE.sub(rf'\1"{OCULTO}"', _QUERY_RE.sub(rf"\1{OCULTO}", texto))


def _headers(headers: httpx.Headers) -> dict[str, str]:
    return {k: OCULTO if k.lower() in _HEADERS_OCULTOS else v for k, v in headers.items()}


def _texto(contenido: bytes, headers: httpx.Headers) -> str | None:
    """Body como texto enmascarado y truncado; None si está vacío o es binario."""
    tipo = headers.get("content-type", "").lower()
    if not contenido or not any(t in tipo for t in _TIPOS_TEXTO):
        return None
    texto = ocultar(contenido.decode("utf-8", errors="replace"))
    return texto[: settings.AUDIT_LLAMADAS_MAX_BODY]


def _body_request(request: httpx.Request) -> str | None:
    try:
        contenido = request.content
    except httpx.RequestNotRead:
        # multipart con un archivo (converter de ONLYOFFICE): no se puede releer ni interesa.
        return "[multipart: no se registra el contenido]"
    return _texto(contenido, request.headers)


class ClienteAuditado(httpx.AsyncClient):
    """`httpx.AsyncClient` que registra cada llamado en la auditoría.

    `servicio` identifica al destino en la UI ("puma", "onlyoffice").
    """

    def __init__(self, *, servicio: str, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.servicio = servicio

    async def send(self, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        ctx = contexto_actual()
        if ctx is None or not settings.AUDIT_LLAMADAS:
            return await super().send(request, **kwargs)

        llamado = AuditCurl(
            request_id=ctx.request_id,
            created_at=utcnow(),
            servicio=self.servicio,
            method=request.method,
            url=ocultar(str(request.url))[:2000],
            request_headers=_headers(request.headers),
            duration_ms=0,
        )
        ctx.llamadas.append(llamado)
        inicio = time.perf_counter()
        try:
            response = await super().send(request, **kwargs)
        except Exception as e:
            llamado.error = ocultar(f"{type(e).__name__}: {e}")[:500]
            raise
        finally:
            llamado.duration_ms = round((time.perf_counter() - inicio) * 1000)
            # Se lee recién después del envío: un body en stream no está disponible antes.
            llamado.request_body = _body_request(request)

        llamado.status_code = response.status_code
        llamado.response_headers = _headers(response.headers)
        if not kwargs.get("stream"):  # con stream=True el body todavía no se leyó
            llamado.response_size = len(response.content)
            llamado.response_body = _texto(response.content, response.headers)
        return response
