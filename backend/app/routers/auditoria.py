"""Consulta de la auditoría (solo admins): requests, cambios de modelos, acciones de negocio y
llamados a servicios externos."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlmodel import Session, col, select

from app.auth import get_current_admin
from app.db import get_session
from app.models import AuditCurl, AuditEntry, AuditLog, AuditTrail, User

router = APIRouter(prefix="/auditoria", tags=["auditoria"])


class UsuarioResumen(BaseModel):
    id: int
    name: str
    email: str


class EntryOut(BaseModel):
    request_id: uuid.UUID
    created_at: datetime
    user: UsuarioResumen | None
    method: str
    path: str
    route: str | None
    status_code: int
    duration_ms: int
    ip: str | None
    user_agent: str | None
    cambios: int
    acciones: int
    llamadas: int


class TrailOut(BaseModel):
    id: int
    request_id: uuid.UUID | None
    created_at: datetime
    user: UsuarioResumen | None
    action: str
    model: str
    model_id: str
    changes: dict[str, Any]


class LogOut(BaseModel):
    id: int
    request_id: uuid.UUID | None
    created_at: datetime
    user: UsuarioResumen | None
    action: str
    model: str | None
    model_id: str | None
    data: dict[str, Any] | None


class CurlResumenOut(BaseModel):
    """Llamado externo sin headers ni bodies (para el listado)."""

    id: int
    request_id: uuid.UUID
    created_at: datetime
    user: UsuarioResumen | None
    servicio: str
    method: str
    url: str
    status_code: int | None
    duration_ms: int
    response_size: int | None
    error: str | None


class CurlOut(CurlResumenOut):
    request_headers: dict[str, str]
    request_body: str | None
    response_headers: dict[str, str] | None
    response_body: str | None


class EntryDetalleOut(EntryOut):
    trails: list[TrailOut]
    logs: list[LogOut]
    curls: list[CurlOut]


def _usuarios(session: Session, ids: set[int | None]) -> dict[int, UsuarioResumen]:
    """Usuarios de una página en una sola consulta (evita N+1)."""
    ids_validos = {i for i in ids if i is not None}
    if not ids_validos:
        return {}
    users = session.exec(select(User).where(col(User.id).in_(ids_validos))).all()
    return {u.id: UsuarioResumen(id=u.id, name=u.name, email=u.email) for u in users if u.id}


def _contar(
    session: Session,
    tabla: type[AuditTrail] | type[AuditLog] | type[AuditCurl],
    request_ids: list[uuid.UUID],
) -> dict[uuid.UUID, int]:
    if not request_ids:
        return {}
    filas = session.exec(
        select(tabla.request_id, func.count())
        .where(col(tabla.request_id).in_(request_ids))
        .group_by(tabla.request_id)
    ).all()
    return {rid: n for rid, n in filas if rid is not None}


def _entries_out(session: Session, entries: list[AuditEntry]) -> list[EntryOut]:
    usuarios = _usuarios(session, {e.user_id for e in entries})
    ids = [e.request_id for e in entries]
    cambios = _contar(session, AuditTrail, ids)
    acciones = _contar(session, AuditLog, ids)
    llamadas = _contar(session, AuditCurl, ids)
    return [
        EntryOut(
            **e.model_dump(exclude={"id", "user_id"}),
            user=usuarios.get(e.user_id) if e.user_id else None,
            cambios=cambios.get(e.request_id, 0),
            acciones=acciones.get(e.request_id, 0),
            llamadas=llamadas.get(e.request_id, 0),
        )
        for e in entries
    ]


def _trails_out(session: Session, trails: list[AuditTrail]) -> list[TrailOut]:
    usuarios = _usuarios(session, {t.user_id for t in trails})
    return [
        TrailOut(
            **t.model_dump(exclude={"user_id"}),
            user=usuarios.get(t.user_id) if t.user_id else None,
        )
        for t in trails
    ]


def _logs_out(session: Session, logs: list[AuditLog]) -> list[LogOut]:
    usuarios = _usuarios(session, {log.user_id for log in logs})
    return [
        LogOut(
            **log.model_dump(exclude={"user_id"}),
            user=usuarios.get(log.user_id) if log.user_id else None,
        )
        for log in logs
    ]


def _curls_out(
    session: Session, curls: list[AuditCurl], modelo: type[CurlResumenOut] = CurlOut
) -> list[CurlResumenOut]:
    usuarios = _usuarios(session, {c.user_id for c in curls})
    return [
        modelo(
            **c.model_dump(exclude={"user_id"}),
            user=usuarios.get(c.user_id) if c.user_id else None,
        )
        for c in curls
    ]


@router.get("/requests", response_model=list[EntryOut])
def listar_requests(
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
    user_id: int | None = None,
    method: str | None = None,
    path: str | None = Query(None, description="Parte de la ruta (sin distinguir mayúsculas)"),
    solo_errores: bool = Query(False, description="Solo status >= 400"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[EntryOut]:
    stmt = select(AuditEntry)
    if user_id is not None:
        stmt = stmt.where(AuditEntry.user_id == user_id)
    if method:
        stmt = stmt.where(AuditEntry.method == method.upper())
    if path:
        stmt = stmt.where(col(AuditEntry.path).icontains(path))
    if solo_errores:
        stmt = stmt.where(AuditEntry.status_code >= 400)
    stmt = stmt.order_by(col(AuditEntry.created_at).desc(), col(AuditEntry.id).desc())
    entries = list(session.exec(stmt.limit(limit).offset(offset)).all())
    return _entries_out(session, entries)


@router.get("/requests/{request_id}", response_model=EntryDetalleOut)
def detalle_request(
    request_id: uuid.UUID,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> EntryDetalleOut:
    entry = session.exec(select(AuditEntry).where(AuditEntry.request_id == request_id)).first()
    if not entry:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request no encontrado")
    trails = session.exec(
        select(AuditTrail).where(AuditTrail.request_id == request_id).order_by(col(AuditTrail.id))
    ).all()
    logs = session.exec(
        select(AuditLog).where(AuditLog.request_id == request_id).order_by(col(AuditLog.id))
    ).all()
    curls = session.exec(
        select(AuditCurl).where(AuditCurl.request_id == request_id).order_by(col(AuditCurl.id))
    ).all()
    [base] = _entries_out(session, [entry])
    return EntryDetalleOut(
        **base.model_dump(),
        trails=_trails_out(session, list(trails)),
        logs=_logs_out(session, list(logs)),
        curls=_curls_out(session, list(curls)),
    )


@router.get("/cambios", response_model=list[TrailOut])
def listar_cambios(
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
    model: str | None = None,
    model_id: str | None = None,
    action: str | None = None,
    user_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[TrailOut]:
    stmt = select(AuditTrail)
    if model:
        stmt = stmt.where(AuditTrail.model == model)
    if model_id:
        stmt = stmt.where(AuditTrail.model_id == model_id)
    if action:
        stmt = stmt.where(AuditTrail.action == action)
    if user_id is not None:
        stmt = stmt.where(AuditTrail.user_id == user_id)
    stmt = stmt.order_by(col(AuditTrail.id).desc())
    return _trails_out(session, list(session.exec(stmt.limit(limit).offset(offset)).all()))


@router.get("/cambios/modelos", response_model=list[str])
def listar_modelos(
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> list[str]:
    """Tablas que tienen cambios registrados (para el filtro de la UI)."""
    return list(session.exec(select(AuditTrail.model).distinct().order_by(AuditTrail.model)).all())


@router.get("/acciones", response_model=list[LogOut])
def listar_acciones(
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
    action: str | None = Query(None, description="Prefijo: 'dictamen' trae dictamen.created, etc."),
    model: str | None = None,
    model_id: str | None = None,
    user_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[LogOut]:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(col(AuditLog.action).startswith(action))
    if model:
        stmt = stmt.where(AuditLog.model == model)
    if model_id:
        stmt = stmt.where(AuditLog.model_id == model_id)
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    stmt = stmt.order_by(col(AuditLog.id).desc())
    return _logs_out(session, list(session.exec(stmt.limit(limit).offset(offset)).all()))


@router.get("/llamadas", response_model=list[CurlResumenOut])
def listar_llamadas(
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
    servicio: str | None = None,
    url: str | None = Query(None, description="Parte de la URL (sin distinguir mayúsculas)"),
    user_id: int | None = None,
    solo_errores: bool = Query(False, description="Status >= 400 o sin respuesta"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CurlResumenOut]:
    """Llamados a servicios externos, sin headers ni bodies: están en el detalle del request."""
    stmt = select(AuditCurl)
    if servicio:
        stmt = stmt.where(AuditCurl.servicio == servicio)
    if url:
        stmt = stmt.where(col(AuditCurl.url).icontains(url))
    if user_id is not None:
        stmt = stmt.where(AuditCurl.user_id == user_id)
    if solo_errores:
        stmt = stmt.where(
            or_(col(AuditCurl.status_code) >= 400, col(AuditCurl.status_code).is_(None))
        )
    stmt = stmt.order_by(col(AuditCurl.id).desc())
    curls = list(session.exec(stmt.limit(limit).offset(offset)).all())
    return _curls_out(session, curls, CurlResumenOut)
