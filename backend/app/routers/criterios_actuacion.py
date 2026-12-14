"""Catálogo de criterios de actuación.

Cualquier usuario logueado los lista y los consulta; solo un admin los crea, modifica o borra.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.audit import audit
from app.auth import get_current_admin, get_current_user
from app.db import get_session
from app.models import CriterioActuacion, User, utcnow
from app.schemas import CriterioActuacionCreate, CriterioActuacionOut, CriterioActuacionUpdate

router = APIRouter(prefix="/criterios-actuacion", tags=["criterios-actuacion"])

DESCRIPCION_DUPLICADA = "Ya existe un criterio de actuación con esa descripción"
EN_USO = "No se puede borrar el criterio de actuación: hay movimientos que lo usan"


def _buscar(session: Session, criterio_id: int) -> CriterioActuacion:
    criterio = session.get(CriterioActuacion, criterio_id)
    if not criterio:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Criterio de actuación no encontrado")
    return criterio


def _verificar_descripcion_libre(
    session: Session, descripcion: str, excepto_id: int | None = None
) -> None:
    stmt = select(CriterioActuacion).where(CriterioActuacion.descripcion == descripcion)
    if excepto_id is not None:
        stmt = stmt.where(CriterioActuacion.id != excepto_id)
    if session.exec(stmt).first():
        raise HTTPException(status.HTTP_409_CONFLICT, DESCRIPCION_DUPLICADA)


def _commit(session: Session) -> None:
    """Commit que traduce la violación del UNIQUE (carrera entre dos requests) a 409."""
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, DESCRIPCION_DUPLICADA) from e


@router.get("", response_model=list[CriterioActuacionOut])
def listar_criterios(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CriterioActuacion]:
    stmt = (
        select(CriterioActuacion)
        .order_by(CriterioActuacion.descripcion)
        .limit(limit)
        .offset(offset)
    )
    if q:
        stmt = stmt.where(CriterioActuacion.descripcion.ilike(f"%{q}%"))  # type: ignore[attr-defined]
    return list(session.exec(stmt).all())


@router.post("", response_model=CriterioActuacionOut, status_code=status.HTTP_201_CREATED)
def crear_criterio(
    data: CriterioActuacionCreate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> CriterioActuacion:
    _verificar_descripcion_libre(session, data.descripcion)
    criterio = CriterioActuacion(descripcion=data.descripcion)
    session.add(criterio)
    audit(session, "criterio_actuacion.created", criterio, descripcion=criterio.descripcion)
    _commit(session)
    session.refresh(criterio)
    return criterio


@router.get("/{criterio_id}", response_model=CriterioActuacionOut)
def obtener_criterio(
    criterio_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> CriterioActuacion:
    return _buscar(session, criterio_id)


@router.patch("/{criterio_id}", response_model=CriterioActuacionOut)
def actualizar_criterio(
    criterio_id: int,
    data: CriterioActuacionUpdate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> CriterioActuacion:
    criterio = _buscar(session, criterio_id)
    cambios = data.model_dump(exclude_unset=True, exclude_none=True)
    if "descripcion" in cambios:
        _verificar_descripcion_libre(session, cambios["descripcion"], excepto_id=criterio_id)
    for campo, valor in cambios.items():
        setattr(criterio, campo, valor)
    criterio.updated_at = utcnow()
    session.add(criterio)
    audit(session, "criterio_actuacion.updated", criterio, campos=sorted(cambios))
    _commit(session)
    session.refresh(criterio)
    return criterio


@router.delete("/{criterio_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_criterio(
    criterio_id: int,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> None:
    criterio = _buscar(session, criterio_id)
    audit(session, "criterio_actuacion.deleted", criterio, descripcion=criterio.descripcion)
    session.delete(criterio)
    try:
        session.commit()
    except IntegrityError as e:
        # FK RESTRICT desde movimientoexpediente.
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EN_USO) from e
