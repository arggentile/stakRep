"""Endpoints de movimientos de expediente. La lógica está en `app.movimientos.service`.

Sin ownership, igual que los expedientes: cualquier usuario logueado puede crear, editar y
borrar. La excepción es el escrito vinculado (`id_escrito`): tiene que ser del usuario.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlmodel import Session

from app.auth import get_current_user
from app.db import get_session
from app.models import User
from app.movimientos import service
from app.movimientos.service import ConflictoError, DatosEscrito, NoEncontradoError
from app.onlyoffice.client import OnlyOfficeClient, get_client
from app.paginacion import paginar
from app.schemas import (
    MovimientoExpedienteCreate,
    MovimientoExpedienteDetalleOut,
    MovimientoExpedienteUpdate,
)

router = APIRouter(prefix="/movimientos-expediente", tags=["movimientos-expediente"])

MAX_ARCHIVO = 20 * 1024 * 1024


@contextmanager
def _errores_http() -> Iterator[None]:
    """Traduce las excepciones del servicio a respuestas HTTP."""
    try:
        yield
    except NoEncontradoError as e:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(e)) from e
    except ConflictoError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    except ValueError as e:
        # Errores de datos del escrito (tipo o extensión inválidos), como en POST /escritos.
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from e


async def _datos_escrito(
    tipo: str, asunto: str, id_destinatario: int, archivo: UploadFile | None
) -> DatosEscrito:
    datos = DatosEscrito(tipo=tipo, asunto=asunto, id_destinatario=id_destinatario)
    if archivo is not None and archivo.filename:
        datos.archivo_nombre = archivo.filename
        datos.archivo_ext = archivo.filename.rsplit(".", 1)[-1].lower()
        datos.archivo_bytes = await archivo.read()
        if len(datos.archivo_bytes) > MAX_ARCHIVO:
            raise HTTPException(413, "Archivo demasiado grande (máx 20 MB).")
    return datos


@router.get("", response_model=list[MovimientoExpedienteDetalleOut])
def listar_movimientos(
    response: Response,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    id_expediente: int | None = None,
    id_estado: UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[dict[str, Any]]:
    """Movimientos filtrados, del más reciente al más viejo. El total va en `X-Total-Count`."""
    stmt = service.consulta(id_expediente=id_expediente, id_estado=id_estado)
    movimientos = paginar(session, stmt, response, limit=limit, offset=offset)
    return [service.a_detalle(m, user) for m in movimientos]


@router.post("", response_model=MovimientoExpedienteDetalleOut, status_code=status.HTTP_201_CREATED)
def crear_movimiento(
    data: MovimientoExpedienteCreate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    with _errores_http():
        movimiento = service.crear(session, user, data.model_dump())
    return service.a_detalle(movimiento, user)


@router.post(
    "/con-escrito",
    response_model=MovimientoExpedienteDetalleOut,
    status_code=status.HTTP_201_CREATED,
)
async def crear_movimiento_con_escrito(
    id_expediente: int = Form(...),
    id_estado: UUID = Form(...),
    descripcion: str = Form(...),
    fecha_creacion: datetime = Form(...),
    id_secretaria: UUID | None = Form(None),
    secretaria: str | None = Form(None),
    id_objeto_pronunciamiento: int | None = Form(None),
    id_tematica: int | None = Form(None),
    id_criterio_actuacion: int | None = Form(None),
    tipo: str = Form(...),
    asunto: str = Form(..., min_length=1, max_length=100),
    id_destinatario: int = Form(..., gt=0),
    archivo: UploadFile | None = File(None),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> dict[str, Any]:
    """Crea el movimiento y un escrito nuevo vinculado (multipart, como `POST /escritos`).

    El escrito queda en borrador para redactarlo en ONLYOFFICE.
    """
    try:
        data = MovimientoExpedienteCreate(
            id_expediente=id_expediente,
            id_estado=id_estado,
            descripcion=descripcion,
            fecha_creacion=fecha_creacion,
            id_secretaria=id_secretaria,
            secretaria=secretaria,
            id_objeto_pronunciamiento=id_objeto_pronunciamiento,
            id_tematica=id_tematica,
            id_criterio_actuacion=id_criterio_actuacion,
        )
    except ValidationError as e:
        raise RequestValidationError(e.errors()) from e

    escrito = await _datos_escrito(tipo, asunto, id_destinatario, archivo)
    with _errores_http():
        movimiento = await service.crear_con_escrito(
            session, client, user, data.model_dump(), escrito
        )
    return service.a_detalle(movimiento, user)


@router.get("/{movimiento_id}", response_model=MovimientoExpedienteDetalleOut)
def obtener_movimiento(
    movimiento_id: UUID,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    with _errores_http():
        movimiento = service.buscar(session, movimiento_id)
    return service.a_detalle(movimiento, user)


@router.post("/{movimiento_id}/escrito", response_model=MovimientoExpedienteDetalleOut)
async def agregar_escrito(
    movimiento_id: UUID,
    tipo: str = Form(...),
    asunto: str = Form(..., min_length=1, max_length=100),
    id_destinatario: int = Form(..., gt=0),
    archivo: UploadFile | None = File(None),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> dict[str, Any]:
    """Crea un escrito nuevo para un movimiento que todavía no tiene (multipart)."""
    escrito = await _datos_escrito(tipo, asunto, id_destinatario, archivo)
    with _errores_http():
        movimiento = service.buscar(session, movimiento_id)
        movimiento = await service.agregar_escrito(session, client, user, movimiento, escrito)
    return service.a_detalle(movimiento, user)


@router.patch("/{movimiento_id}", response_model=MovimientoExpedienteDetalleOut)
def actualizar_movimiento(
    movimiento_id: UUID,
    data: MovimientoExpedienteUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    with _errores_http():
        movimiento = service.buscar(session, movimiento_id)
        movimiento = service.actualizar(
            session, user, movimiento, data.model_dump(exclude_unset=True)
        )
    return service.a_detalle(movimiento, user)


@router.delete("/{movimiento_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_movimiento(
    movimiento_id: UUID,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> None:
    with _errores_http():
        service.borrar(session, service.buscar(session, movimiento_id))
