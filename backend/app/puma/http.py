"""Helpers para usar el cliente PUMA desde endpoints FastAPI."""

from collections.abc import Awaitable
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status

from app.models import User
from app.puma.client import (
    PumaClienteError,
    PumaConfigError,
    PumaError,
    PumaValidacionError,
)


def persona_puma(user: User) -> UUID:
    """id_persona a mandar a PUMA: siempre la del usuario logueado."""
    if user.id_persona_puma is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Tu usuario no tiene una persona de PUMA asociada"
        )
    return user.id_persona_puma


async def llamar_puma(coro: Awaitable[Any]) -> Any:
    """Traduce los errores del cliente PUMA a respuestas HTTP con mensaje en español."""
    try:
        return await coro
    except PumaValidacionError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e
    except PumaConfigError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
    except PumaClienteError as e:
        if e.status_code == status.HTTP_403_FORBIDDEN:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "No tenés acceso a ese expediente en PUMA"
            ) from e
        if e.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "No se encontró en PUMA") from e
        # 401 (apikey mal) y otros 4xx son problema nuestro, no del usuario.
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Error consultando PUMA") from e
    except PumaError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(e)) from e
