"""Adjuntos de expedientes y de movimientos.

Sin ownership, como los expedientes y movimientos: cualquier usuario logueado lista, sube y
borra. La descarga es `GET /attachments/{id}/download`.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlmodel import Session

from app import adjuntos
from app.audit import audit
from app.auth import get_current_user
from app.db import get_session
from app.models import (
    Attachment,
    Expediente,
    ExpedienteAdjunto,
    MovimientoAdjunto,
    MovimientoExpediente,
    User,
)
from app.schemas import AttachmentOut

router = APIRouter(tags=["adjuntos"])

NO_EXISTE_ADJUNTO = "No existe el adjunto."


def _expediente(session: Session, expediente_id: int) -> Expediente:
    expediente = session.get(Expediente, expediente_id)
    if expediente is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    return expediente


def _movimiento(session: Session, movimiento_id: UUID) -> MovimientoExpediente:
    movimiento = session.get(MovimientoExpediente, movimiento_id)
    if movimiento is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movimiento no encontrado")
    return movimiento


def _commit_alta(session: Session, adjunto: Attachment) -> None:
    """Si el commit falla, el archivo ya escrito no queda huérfano en el disco."""
    try:
        session.commit()
    except Exception:
        session.rollback()
        adjuntos.borrar_archivos([adjuntos.ruta(adjunto)])
        raise


def _borrar(session: Session, adjunto: Attachment, **datos: object) -> None:
    audit(session, "adjunto.deleted", adjunto, filename=adjunto.filename, **datos)
    rutas = adjuntos.borrar(session, [adjunto])
    session.commit()
    adjuntos.borrar_archivos(rutas)


# ---------- expedientes ----------


@router.get("/expedientes/{expediente_id}/adjuntos", response_model=list[AttachmentOut])
def listar_adjuntos_expediente(
    expediente_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> list[Attachment]:
    _expediente(session, expediente_id)
    return adjuntos.de_expediente(session, expediente_id)


@router.post(
    "/expedientes/{expediente_id}/adjuntos",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def subir_adjunto_expediente(
    expediente_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Attachment:
    _expediente(session, expediente_id)
    adjunto = await adjuntos.guardar(session, file)
    session.add(ExpedienteAdjunto(id_attachment=adjunto.id, id_expediente=expediente_id))
    audit(
        session, "adjunto.created", adjunto, filename=adjunto.filename, id_expediente=expediente_id
    )
    _commit_alta(session, adjunto)
    session.refresh(adjunto)
    return adjunto


@router.delete(
    "/expedientes/{expediente_id}/adjuntos/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def borrar_adjunto_expediente(
    expediente_id: int,
    attachment_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> None:
    vinculo = session.get(ExpedienteAdjunto, attachment_id)
    adjunto = session.get(Attachment, attachment_id)
    if vinculo is None or adjunto is None or vinculo.id_expediente != expediente_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_EXISTE_ADJUNTO)
    _borrar(session, adjunto, id_expediente=expediente_id)


# ---------- movimientos ----------


@router.get("/movimientos-expediente/{movimiento_id}/adjuntos", response_model=list[AttachmentOut])
def listar_adjuntos_movimiento(
    movimiento_id: UUID,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> list[Attachment]:
    _movimiento(session, movimiento_id)
    return adjuntos.de_movimiento(session, movimiento_id)


@router.post(
    "/movimientos-expediente/{movimiento_id}/adjuntos",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def subir_adjunto_movimiento(
    movimiento_id: UUID,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Attachment:
    _movimiento(session, movimiento_id)
    adjunto = await adjuntos.guardar(session, file)
    session.add(MovimientoAdjunto(id_attachment=adjunto.id, id_movimiento=movimiento_id))
    audit(
        session,
        "adjunto.created",
        adjunto,
        filename=adjunto.filename,
        id_movimiento=str(movimiento_id),
    )
    _commit_alta(session, adjunto)
    session.refresh(adjunto)
    return adjunto


@router.delete(
    "/movimientos-expediente/{movimiento_id}/adjuntos/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def borrar_adjunto_movimiento(
    movimiento_id: UUID,
    attachment_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> None:
    vinculo = session.get(MovimientoAdjunto, attachment_id)
    adjunto = session.get(Attachment, attachment_id)
    if vinculo is None or adjunto is None or vinculo.id_movimiento != movimiento_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NO_EXISTE_ADJUNTO)
    _borrar(session, adjunto, id_movimiento=str(movimiento_id))
