"""Descarga de adjuntos por id. Se suben y se borran desde su expediente o movimiento
(ver routers/adjuntos.py)."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlmodel import Session

from app import adjuntos
from app.auth import get_current_user
from app.db import get_session
from app.models import Attachment, User

router = APIRouter(prefix="/attachments", tags=["attachments"])


@router.get("/{attachment_id}/download")
def download_attachment(
    attachment_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> FileResponse:
    attachment = session.get(Attachment, attachment_id)
    if not attachment:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")

    file_path = adjuntos.ruta(attachment)
    if not file_path.is_file():
        raise HTTPException(status.HTTP_410_GONE, "Archivo no disponible")

    return FileResponse(file_path, media_type=attachment.content_type, filename=attachment.filename)
