"""Endpoints que consultan la API de PUMA en nombre del usuario logueado.

El `id_persona` que se manda a PUMA sale siempre de `User.id_persona_puma`: el cliente
del front no puede elegir consultar como otra persona. Las respuestas de PUMA se
devuelven tal cual (no hay schema documentado).
"""

from typing import Any

from fastapi import APIRouter, Depends, Query, Response

from app.auth import get_current_user
from app.models import User
from app.puma.client import PumaClient, get_puma_client
from app.puma.http import llamar_puma, persona_puma

router = APIRouter(prefix="/puma", tags=["puma"])


@router.get("/mis-expedientes")
async def mis_expedientes(
    response: Response,
    caratula: str | None = None,
    page: int | None = Query(default=None, ge=1),
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await llamar_puma(
        puma.mis_expedientes(persona_puma(user), caratula=caratula, page=page, expand=expand),
        response,
    )


@router.get("/expedientes/{id_expediente}/detalle")
async def detalle_expediente(
    response: Response,
    id_expediente: str,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await llamar_puma(
        puma.detalle_expediente(id_expediente, persona_puma(user), expand=expand), response
    )


@router.get("/expedientes/{id_expediente}/movimientos")
async def movimientos_expediente(
    response: Response,
    id_expediente: str,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await llamar_puma(
        puma.movimientos_expediente(id_expediente, persona_puma(user), expand=expand), response
    )


@router.get("/expedientes/{id_expediente}/organismos-habilitados")
async def organismos_habilitados(
    response: Response,
    id_expediente: str,
    expand: str | None = None,
    _user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    """Organismos ante los que se puede presentar en el expediente (envío simple)."""
    return await llamar_puma(puma.organismos_habilitados(id_expediente, expand=expand), response)


@router.get("/expedientes/{id_expediente}/tipos-movimiento")
async def tipos_movimiento(
    response: Response,
    id_expediente: str,
    id_organismo: str = Query(min_length=1, max_length=100),
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    """Tipos de escrito que se pueden presentar ante `id_organismo` (para el envío simple)."""
    return await llamar_puma(
        puma.tipos_movimientos_by_organismo(
            id_expediente, id_organismo, persona_puma(user), expand=expand
        ),
        response,
    )


@router.get("/movimientos/{id_expediente_movimiento}/archivos/{id_archivo}")
async def archivo_movimiento(
    response: Response,
    id_expediente_movimiento: str,
    id_archivo: str,
    es_archivo_principal: bool = False,
    id_notificacion: str | None = None,
    expand: str | None = None,
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    return await llamar_puma(
        puma.archivo_movimiento(
            id_expediente_movimiento,
            persona_puma(user),
            id_archivo,
            es_archivo_principal,
            id_notificacion=id_notificacion,
            expand=expand,
        ),
        response,
    )


@router.get("/empleados")
async def empleados(
    response: Response,
    apellido_nombre: str | None = Query(default=None, max_length=200),
    numero: str | None = Query(default=None, max_length=50),
    page: int | None = Query(default=None, ge=1),
    _user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    """Empleados de PUMA (firmantes) para el autocompletar. No necesita persona PUMA."""
    return await llamar_puma(puma.empleados(apellido_nombre, numero, page=page), response)


@router.get("/organismos")
async def organismos(
    response: Response,
    descripcion: str | None = Query(default=None, max_length=200),
    page: int | None = Query(default=None, ge=1),
    _user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    """Organismos de PUMA (secretarías) para el autocompletar. No necesita persona PUMA."""
    return await llamar_puma(puma.organismos(descripcion, page=page), response)
