"""Endpoints que consultan la API de PUMA en nombre del usuario logueado.

El `id_persona` que se manda a PUMA sale siempre de `User.id_persona_puma`: el cliente
del front no puede elegir consultar como otra persona. Las respuestas de PUMA se
devuelven tal cual (no hay schema documentado).
"""

from collections.abc import Awaitable
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.auth import get_current_user
from app.models import User
from app.puma.client import (
    PumaClient,
    PumaClienteError,
    PumaConfigError,
    PumaError,
    PumaValidacionError,
    get_puma_client,
)

router = APIRouter(prefix="/puma", tags=["puma"])


def _persona(user: User) -> UUID:
    if user.id_persona_puma is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Tu usuario no tiene una persona de PUMA asociada"
        )
    return user.id_persona_puma


async def _llamar(coro: Awaitable[Any]) -> Any:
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


@router.get("/mis-expedientes")
async def mis_expedientes(
    caratula: str | None = None,
    page: int | None = Query(default=None, ge=1),
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await _llamar(
        puma.mis_expedientes(_persona(user), caratula=caratula, page=page, expand=expand)
    )


@router.get("/expedientes/{id_expediente}/detalle")
async def detalle_expediente(
    id_expediente: str,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await _llamar(puma.detalle_expediente(id_expediente, _persona(user), expand=expand))


@router.get("/expedientes/{id_expediente}/movimientos")
async def movimientos_expediente(
    id_expediente: str,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await _llamar(puma.movimientos_expediente(id_expediente, _persona(user), expand=expand))


@router.get("/movimientos/{id_expediente_movimiento}/archivos/{id_archivo}")
async def archivo_movimiento(
    id_expediente_movimiento: str,
    id_archivo: str,
    es_archivo_principal: bool = False,
    id_notificacion: str | None = None,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await _llamar(
        puma.archivo_movimiento(
            id_expediente_movimiento,
            _persona(user),
            id_archivo,
            es_archivo_principal,
            id_notificacion=id_notificacion,
            expand=expand,
        )
    )
