"""Endpoints de attachments: upload a un post y descarga por id."""

import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlmodel import Session

from app.auth import get_current_user
from app.config import settings
from app.db import get_session
from app.models import Attachment, Post, User
from app.schemas import AttachmentOut

router = APIRouter(tags=["attachments"])

ALLOWED_TYPES = {
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
    "application/pdf",
    "text/plain",
    "application/zip",
}


@router.post(
    "/posts/{post_id}/attachments",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_attachment(
    post_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> AttachmentOut:
    post = session.get(Post, post_id)
    if not post:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Post no encontrado")
    if post.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No sos el autor del post")

    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Tipo no permitido: {file.content_type}. Permitidos: {', '.join(sorted(ALLOWED_TYPES))}",
        )

    # Leer contenido respetando el límite
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"Archivo supera el máximo de {settings.MAX_UPLOAD_MB} MB",
        )

    # Guardar en disco con nombre random (evita colisiones y path traversal)
    upload_dir = Path(settings.UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)

    extension = Path(file.filename or "").suffix.lower()[:10]
    stored_name = f"{secrets.token_urlsafe(16)}{extension}"
    file_path = upload_dir / stored_name
    file_path.write_bytes(content)

    attachment = Attachment(
        post_id=post_id,
        filename=file.filename or stored_name,
        stored_name=stored_name,
        content_type=file.content_type,
        size=len(content),
    )
    session.add(attachment)
    session.commit()
    session.refresh(attachment)

    return AttachmentOut(
        id=attachment.id,  # type: ignore[arg-type]
        filename=attachment.filename,
        content_type=attachment.content_type,
        size=attachment.size,
        created_at=attachment.created_at,
    )


@router.get("/attachments/{attachment_id}/download")
def download_attachment(
    attachment_id: int, session: Session = Depends(get_session)
) -> FileResponse:
    attachment = session.get(Attachment, attachment_id)
    if not attachment:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")

    file_path = Path(settings.UPLOAD_DIR) / attachment.stored_name
    if not file_path.is_file():
        raise HTTPException(status.HTTP_410_GONE, "Archivo no disponible")

    return FileResponse(
        file_path,
        media_type=attachment.content_type,
        filename=attachment.filename,
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(
    attachment_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> None:
    attachment = session.get(Attachment, attachment_id)
    if not attachment:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Archivo no encontrado")

    post = session.get(Post, attachment.post_id)
    if not post or post.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No tenés permiso")

    file_path = Path(settings.UPLOAD_DIR) / attachment.stored_name
    file_path.unlink(missing_ok=True)

    session.delete(attachment)
    session.commit()
