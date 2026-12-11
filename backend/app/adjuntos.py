"""Archivos adjuntos: validación, guardado en disco y borrado.

Un `Attachment` es la fila + el archivo en `UPLOAD_DIR`. Se vincula a un expediente o a un
movimiento con las tablas intermedias; al borrar el vínculo (o el expediente/movimiento) se
borra también el adjunto, para no dejar archivos huérfanos.

Los archivos se borran del disco recién después del commit: si el commit falla, siguen ahí.
"""

import secrets
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlmodel import Session, col, select

from app.config import settings
from app.models import Attachment, ExpedienteAdjunto, MovimientoAdjunto, MovimientoExpediente

TIPOS_PERMITIDOS = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.oasis.opendocument.text",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.oasis.opendocument.spreadsheet",
    "application/zip",
    "text/plain",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/gif",
}


def ruta(adjunto: Attachment) -> Path:
    return Path(settings.UPLOAD_DIR) / adjunto.stored_name


async def guardar(session: Session, archivo: UploadFile) -> Attachment:
    """Valida tipo y tamaño, escribe el archivo con nombre aleatorio y agrega el `Attachment`
    a la sesión (con flush, para tener el id). Si después falla el commit, llamar a
    `borrar_archivos([ruta(adjunto)])`."""
    if archivo.content_type not in TIPOS_PERMITIDOS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Tipo de archivo no permitido: {archivo.content_type}",
        )
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    contenido = await archivo.read(max_bytes + 1)
    if len(contenido) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"El archivo supera el máximo de {settings.MAX_UPLOAD_MB} MB",
        )
    if not contenido:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El archivo está vacío")

    # Nombre aleatorio: evita colisiones y path traversal. Se conserva solo la extensión.
    extension = Path(archivo.filename or "").suffix.lower()[:10]
    adjunto = Attachment(
        filename=archivo.filename or "archivo",
        stored_name=f"{secrets.token_urlsafe(16)}{extension}",
        content_type=archivo.content_type,
        size=len(contenido),
    )
    destino = ruta(adjunto)
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    session.add(adjunto)
    session.flush()
    return adjunto


def borrar(session: Session, adjuntos: list[Attachment]) -> list[Path]:
    """Borra las filas (el vínculo cae por CASCADE). Devuelve las rutas a borrar del disco
    después del commit, con `borrar_archivos`."""
    rutas = [ruta(a) for a in adjuntos]
    for adjunto in adjuntos:
        session.delete(adjunto)
    return rutas


def borrar_archivos(rutas: list[Path]) -> None:
    for r in rutas:
        r.unlink(missing_ok=True)


def de_expediente(session: Session, id_expediente: int) -> list[Attachment]:
    stmt = (
        select(Attachment)
        .join(ExpedienteAdjunto)
        .where(ExpedienteAdjunto.id_expediente == id_expediente)
        .order_by(col(Attachment.created_at), col(Attachment.id))
    )
    return list(session.exec(stmt).all())


def de_movimiento(session: Session, id_movimiento: object) -> list[Attachment]:
    stmt = (
        select(Attachment)
        .join(MovimientoAdjunto)
        .where(MovimientoAdjunto.id_movimiento == id_movimiento)
        .order_by(col(Attachment.created_at), col(Attachment.id))
    )
    return list(session.exec(stmt).all())


def de_expediente_y_sus_movimientos(session: Session, id_expediente: int) -> list[Attachment]:
    """Todo lo que hay que borrar junto con el expediente."""
    stmt = (
        select(Attachment)
        .join(MovimientoAdjunto)
        .join(MovimientoExpediente)
        .where(MovimientoExpediente.id_expediente == id_expediente)
    )
    return de_expediente(session, id_expediente) + list(session.exec(stmt).all())
