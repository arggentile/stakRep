"""Endpoints de firma para la aplicación web (usuario logueado).

La pantalla `/firma` lista los escritos finalizados, arma una carpeta con los elegidos y le da
al usuario el token para el firmador externo; después consulta la carpeta hasta que el
firmador sube los PDF firmados por `/sync-firma/*`.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import exists, func
from sqlmodel import Session, col, or_, select

from app.auth import get_current_user
from app.config import settings
from app.db import get_session
from app.firma import service, tokens
from app.models import (
    CarpetaFirma,
    CarpetaFirmaDocumento,
    Escrito,
    FirmaEscrito,
    User,
    utcnow,
)
from app.onlyoffice.client import OnlyOfficeClient, get_client
from app.paginacion import paginar

router = APIRouter(prefix="/firma", tags=["firma"])


# ---------- schemas ----------


class EscritoFirmaOut(BaseModel):
    id: int
    referencia: str
    tipo: str
    asunto: str
    destinatario: str
    finalizado_at: datetime | None
    firmas: int
    ultima_firma_at: datetime | None
    ultima_firma_cn: str | None
    carpeta_pendiente: uuid.UUID | None


class FirmaOut(BaseModel):
    id: int
    escrito_id: int
    carpeta_id: uuid.UUID | None
    sha256: str
    tamanio: int
    certificado_cn: str | None
    certificado_serial: str | None
    certificado_emisor: str | None
    certificado_huella: str | None
    created_at: datetime


class DocumentoCarpetaOut(BaseModel):
    escrito_id: int
    referencia: str
    asunto: str
    estado: str
    error: str | None
    firmado_at: datetime | None


class CarpetaOut(BaseModel):
    id: uuid.UUID
    estado: str
    created_at: datetime
    expires_at: datetime
    token_revocado: bool
    certificado_cn: str | None
    certificado_serial: str | None
    certificado_emisor: str | None
    certificado_huella: str | None
    documentos: list[DocumentoCarpetaOut]


class CarpetaIn(BaseModel):
    escrito_ids: list[int] = Field(min_length=1, max_length=service.MAX_DOCUMENTOS)


class TokenOut(BaseModel):
    """Lo que necesita el firmador para operar la carpeta."""

    token: str
    api_url: str
    url_firmador: str | None  # link de protocolo propio, si FIRMA_CLIENTE_URL está configurada
    # Contenido y nombre del .cp-sign que abre el firmador PJRN (solo con FIRMA_RSA_CLAVE_PRIVADA).
    archivo_firma: str | None = None
    archivo_nombre: str | None = None


class CarpetaCreadaOut(TokenOut):
    carpeta: CarpetaOut


# ---------- helpers ----------


def _carpeta_out(session: Session, carpeta: CarpetaFirma) -> CarpetaOut:
    docs = [
        DocumentoCarpetaOut(
            escrito_id=d.escrito_id,
            referencia=d.escrito.referencia if d.escrito else "",
            asunto=d.escrito.asunto if d.escrito else "",
            estado=d.estado,
            error=d.error,
            firmado_at=d.firmado_at,
        )
        for d in service.documentos_de(session, carpeta)
    ]
    return CarpetaOut(**carpeta.model_dump(exclude={"documentos"}), documentos=docs)


def _token_out(carpeta: CarpetaFirma, token: str) -> dict[str, Any]:
    url = None
    if settings.FIRMA_CLIENTE_URL:
        url = settings.FIRMA_CLIENTE_URL.format(
            api=quote(settings.FIRMA_API_URL, safe=""),
            carpeta_id=quote(str(carpeta.id), safe=""),
            token=quote(token, safe=""),
        )
    rsa = tokens.modo_rsa()
    return {
        "token": token,
        "api_url": settings.FIRMA_API_URL,
        "url_firmador": url,
        "archivo_firma": tokens.archivo_firma(token) if rsa else None,
        "archivo_nombre": tokens.nombre_archivo(carpeta.id) if rsa else None,
    }


def _carpeta(session: Session, id: uuid.UUID, user: User) -> CarpetaFirma:
    try:
        return service.carpeta_propia(session, id, user)
    except service.NoEncontradoError as e:
        raise HTTPException(404, str(e)) from e


def _escrito_propio(session: Session, id: int, user: User) -> Escrito:
    esc = session.get(Escrito, id)
    if esc is None or esc.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el escrito.")
    return esc


# ---------- escritos ----------


FiltroFirma = Literal["todos", "sin-firma", "firmados", "en-carpeta"]


@router.get("/escritos", response_model=list[EscritoFirmaOut])
def listar_escritos(
    response: Response,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    filtro: FiltroFirma = "todos",
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[EscritoFirmaOut]:
    """Escritos finalizados del usuario con el resumen de sus firmas, paginados (total en
    `X-Total-Count`). `q` busca en referencia, asunto, tipo, destinatario y firmante."""
    firmado = exists().where(FirmaEscrito.escrito_id == Escrito.id)
    en_carpeta = exists().where(
        CarpetaFirmaDocumento.escrito_id == Escrito.id,
        CarpetaFirmaDocumento.carpeta_id == CarpetaFirma.id,
        CarpetaFirma.estado == service.PENDIENTE,
        CarpetaFirma.expires_at > utcnow(),
    )
    stmt = (
        select(Escrito)
        .where(Escrito.user_id == user.id, Escrito.estado == "finalizado")
        .order_by(col(Escrito.finalizado_at).desc(), col(Escrito.id).desc())
    )
    if filtro == "sin-firma":
        stmt = stmt.where(~firmado)
    elif filtro == "firmados":
        stmt = stmt.where(firmado)
    elif filtro == "en-carpeta":
        stmt = stmt.where(en_carpeta)
    if q and q.strip():
        patron = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                col(Escrito.referencia).ilike(patron),
                col(Escrito.asunto).ilike(patron),
                col(Escrito.tipo).ilike(patron),
                col(Escrito.destinatario).ilike(patron),
                exists().where(
                    FirmaEscrito.escrito_id == Escrito.id,
                    col(FirmaEscrito.certificado_cn).ilike(patron),
                ),
            )
        )
    escritos = paginar(session, stmt, response, limit=limit, offset=offset)
    ids = [e.id for e in escritos]
    if not ids:
        return []

    conteo = dict(
        session.exec(
            select(FirmaEscrito.escrito_id, func.count())
            .where(col(FirmaEscrito.escrito_id).in_(ids))
            .group_by(FirmaEscrito.escrito_id)
        ).all()
    )
    ultimas: dict[int, FirmaEscrito] = {}
    for f in session.exec(
        select(FirmaEscrito)
        .where(col(FirmaEscrito.escrito_id).in_(ids))
        .order_by(col(FirmaEscrito.id))
    ).all():
        ultimas[f.escrito_id] = f
    pendientes = dict(
        session.exec(
            select(CarpetaFirmaDocumento.escrito_id, CarpetaFirma.id)
            .join(CarpetaFirma)
            .where(
                col(CarpetaFirmaDocumento.escrito_id).in_(ids),
                CarpetaFirma.estado == service.PENDIENTE,
                CarpetaFirma.expires_at > utcnow(),
            )
        ).all()
    )

    return [
        EscritoFirmaOut(
            id=e.id,  # type: ignore[arg-type]
            referencia=e.referencia,
            tipo=e.tipo,
            asunto=e.asunto,
            destinatario=e.destinatario,
            finalizado_at=e.finalizado_at,
            firmas=conteo.get(e.id, 0),
            ultima_firma_at=ultimas[e.id].created_at if e.id in ultimas else None,
            ultima_firma_cn=ultimas[e.id].certificado_cn if e.id in ultimas else None,
            carpeta_pendiente=pendientes.get(e.id),
        )
        for e in escritos
    ]


@router.get("/escritos/{id}/firmas", response_model=list[FirmaOut])
def listar_firmas(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> list[FirmaEscrito]:
    _escrito_propio(session, id, user)
    return service.firmas_de(session, id)


@router.get("/escritos/{id}/pdf")
def descargar_pdf(
    id: int,
    original: bool = False,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> FileResponse:
    """Último PDF firmado del escrito; con `?original=true`, el PDF sin firmar."""
    esc = _escrito_propio(session, id, user)
    if original:
        ruta = service.ruta_pdf_base(esc)
        if not ruta.is_file():
            raise HTTPException(404, "Todavía no se generó el PDF de este escrito.")
        return FileResponse(
            ruta, media_type="application/pdf", filename=service.nombre_pdf(esc, False)
        )
    firma = service.ultima_firma(session, id)
    if firma is None:
        raise HTTPException(404, "El escrito todavía no está firmado.")
    ruta = service.ruta_firma(firma)
    if not ruta.is_file():
        raise HTTPException(410, "Archivo firmado no disponible.")
    return FileResponse(ruta, media_type="application/pdf", filename=service.nombre_pdf(esc, True))


# ---------- carpetas ----------


@router.get("/carpetas", response_model=list[CarpetaOut])
def listar_carpetas(
    response: Response,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CarpetaOut]:
    """Carpetas del usuario, de la más nueva a la más vieja. El total va en `X-Total-Count`."""
    carpetas = paginar(
        session, service.consulta_carpetas(user), response, limit=limit, offset=offset
    )
    return [_carpeta_out(session, service.actualizar_vencimiento(session, c)) for c in carpetas]


@router.post("/carpetas", response_model=CarpetaCreadaOut, status_code=201)
async def crear_carpeta(
    body: CarpetaIn,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> CarpetaCreadaOut:
    try:
        creada = await service.crear_carpeta(session, client, user, body.escrito_ids)
    except service.NoEncontradoError as e:
        raise HTTPException(404, str(e)) from e
    except service.ConflictoError as e:
        raise HTTPException(409, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    return CarpetaCreadaOut(
        carpeta=_carpeta_out(session, creada.carpeta), **_token_out(creada.carpeta, creada.token)
    )


@router.get("/carpetas/{id}", response_model=CarpetaOut)
def obtener_carpeta(
    id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> CarpetaOut:
    return _carpeta_out(session, _carpeta(session, id, user))


@router.post("/carpetas/{id}/token", response_model=TokenOut)
def reemitir_token(
    id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> TokenOut:
    """Token nuevo para la carpeta; el anterior deja de servir."""
    carpeta = _carpeta(session, id, user)
    try:
        token = service.reemitir_token(session, carpeta)
    except service.ConflictoError as e:
        raise HTTPException(409, str(e)) from e
    return TokenOut(**_token_out(carpeta, token))


@router.post("/carpetas/{id}/cancelar", response_model=CarpetaOut)
def cancelar_carpeta(
    id: uuid.UUID,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> CarpetaOut:
    carpeta = _carpeta(session, id, user)
    try:
        service.cancelar(session, carpeta)
    except service.ConflictoError as e:
        raise HTTPException(409, str(e)) from e
    return _carpeta_out(session, carpeta)
