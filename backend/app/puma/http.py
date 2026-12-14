"""Helpers para usar el cliente PUMA desde endpoints FastAPI."""

from collections.abc import Awaitable
from typing import Any
from uuid import UUID

from fastapi import HTTPException, Response, status

from app.models import User
from app.puma.client import (
    PumaClienteError,
    PumaConfigError,
    PumaError,
    PumaRespuesta,
    PumaValidacionError,
)
from app.puma.envios import EnvioRechazadoError

# Header con la URL consultada a PUMA (apikey enmascarada), para mostrarla en el front.
HEADER_URL_PUMA = "X-Puma-Url"


def persona_puma(user: User) -> UUID:
    """id_persona a mandar a PUMA: siempre la del usuario logueado."""
    if user.id_persona_puma is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Tu usuario no tiene una persona de PUMA asociada"
        )
    return user.id_persona_puma


async def llamar_puma(coro: Awaitable[PumaRespuesta], response: Response) -> Any:
    """Ejecuta la consulta, devuelve los datos de PUMA y agrega el header X-Puma-Url.

    Traduce los errores del cliente PUMA a respuestas HTTP con mensaje en español
    (también con X-Puma-Url si la consulta llegó a armarse).
    """
    try:
        resultado = await coro
    except PumaError as e:
        headers = {HEADER_URL_PUMA: e.url} if e.url else None
        raise _http_error(e, headers) from e
    response.headers[HEADER_URL_PUMA] = resultado.url
    return resultado.datos


def _http_error(e: PumaError, headers: dict[str, str] | None) -> HTTPException:
    if isinstance(e, PumaValidacionError):
        return HTTPException(status.HTTP_400_BAD_REQUEST, str(e), headers)
    if isinstance(e, PumaConfigError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e), headers)
    if isinstance(e, PumaClienteError):
        if e.status_code == status.HTTP_403_FORBIDDEN:
            return HTTPException(
                status.HTTP_403_FORBIDDEN, "No tenés acceso a ese expediente en PUMA", headers
            )
        if e.status_code == status.HTTP_404_NOT_FOUND:
            return HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró en PUMA", headers)
        # 401 (apikey mal) y otros 4xx son problema nuestro, no del usuario.
        return HTTPException(status.HTTP_502_BAD_GATEWAY, "Error consultando PUMA", headers)
    return HTTPException(status.HTTP_502_BAD_GATEWAY, str(e), headers)


# Header con el id del registro en envio_puma, también en las respuestas de error.
HEADER_ENVIO_PUMA = "X-Envio-Puma"


def error_envio(e: PumaError, envio_id: str) -> HTTPException:
    """Error HTTP para un envío que PUMA no aceptó. Muestra el mensaje de PUMA si lo mandó
    (como el Yii: "Puma: <data.message>")."""
    headers = {HEADER_ENVIO_PUMA: envio_id}
    if e.url:
        headers[HEADER_URL_PUMA] = e.url
    mensaje = e.mensaje_puma
    # Rechazos de negocio (datos inválidos para PUMA): el usuario puede corregirlos.
    if isinstance(e, EnvioRechazadoError) or (
        isinstance(e, PumaClienteError) and e.status_code in (400, 409, 422)
    ):
        return HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Puma: {mensaje}" if mensaje else "PUMA rechazó el envío",
            headers,
        )
    error = _http_error(e, headers)
    if mensaje and error.status_code == status.HTTP_502_BAD_GATEWAY:
        error.detail = f"Puma: {mensaje}"
    return error
