"""Catálogo de temáticas.

Cualquier usuario logueado las lista y las consulta; solo un admin las crea, modifica o borra.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.audit import audit
from app.auth import get_current_admin, get_current_user
from app.db import get_session
from app.models import Tematica, User
from app.schemas import TematicaCreate, TematicaOut, TematicaUpdate

router = APIRouter(prefix="/tematicas", tags=["tematicas"])

DESCRIPCION_DUPLICADA = "Ya existe una temática con esa descripción"
EN_USO = "No se puede borrar la temática: hay movimientos que la usan"


def _buscar(session: Session, tematica_id: int) -> Tematica:
    tematica = session.get(Tematica, tematica_id)
    if not tematica:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Temática no encontrada")
    return tematica


def _verificar_descripcion_libre(
    session: Session, descripcion: str, excepto_id: int | None = None
) -> None:
    stmt = select(Tematica).where(Tematica.descripcion == descripcion)
    if excepto_id is not None:
        stmt = stmt.where(Tematica.id != excepto_id)
    if session.exec(stmt).first():
        raise HTTPException(status.HTTP_409_CONFLICT, DESCRIPCION_DUPLICADA)


def _commit(session: Session) -> None:
    """Commit que traduce la violación del UNIQUE (carrera entre dos requests) a 409."""
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, DESCRIPCION_DUPLICADA) from e


@router.get("", response_model=list[TematicaOut])
def listar_tematicas(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[Tematica]:
    stmt = select(Tematica).order_by(Tematica.descripcion).limit(limit).offset(offset)
    if q:
        stmt = stmt.where(Tematica.descripcion.ilike(f"%{q}%"))  # type: ignore[attr-defined]
    return list(session.exec(stmt).all())


@router.post("", response_model=TematicaOut, status_code=status.HTTP_201_CREATED)
def crear_tematica(
    data: TematicaCreate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> Tematica:
    _verificar_descripcion_libre(session, data.descripcion)
    tematica = Tematica(descripcion=data.descripcion)
    session.add(tematica)
    audit(session, "tematica.created", tematica, descripcion=tematica.descripcion)
    _commit(session)
    session.refresh(tematica)
    return tematica


@router.get("/{tematica_id}", response_model=TematicaOut)
def obtener_tematica(
    tematica_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Tematica:
    return _buscar(session, tematica_id)


@router.patch("/{tematica_id}", response_model=TematicaOut)
def actualizar_tematica(
    tematica_id: int,
    data: TematicaUpdate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> Tematica:
    tematica = _buscar(session, tematica_id)
    cambios = data.model_dump(exclude_unset=True, exclude_none=True)
    if "descripcion" in cambios:
        _verificar_descripcion_libre(session, cambios["descripcion"], excepto_id=tematica_id)
    for campo, valor in cambios.items():
        setattr(tematica, campo, valor)
    session.add(tematica)
    audit(session, "tematica.updated", tematica, campos=sorted(cambios))
    _commit(session)
    session.refresh(tematica)
    return tematica


@router.delete("/{tematica_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_tematica(
    tematica_id: int,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> None:
    tematica = _buscar(session, tematica_id)
    audit(session, "tematica.deleted", tematica, descripcion=tematica.descripcion)
    session.delete(tematica)
    try:
        session.commit()
    except IntegrityError as e:
        # FK RESTRICT desde movimientoexpediente.
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EN_USO) from e
