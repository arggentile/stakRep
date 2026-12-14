"""Catálogo de objetos de pronunciamiento.

Cualquier usuario logueado los lista y los consulta; solo un admin los crea, modifica o borra.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.audit import audit
from app.auth import get_current_admin, get_current_user
from app.db import get_session
from app.models import ObjetoPronunciamiento, User, utcnow
from app.schemas import (
    ObjetoPronunciamientoCreate,
    ObjetoPronunciamientoOut,
    ObjetoPronunciamientoUpdate,
)

router = APIRouter(prefix="/objetos-pronunciamiento", tags=["objetos-pronunciamiento"])

DESCRIPCION_DUPLICADA = "Ya existe un objeto de pronunciamiento con esa descripción"
EN_USO = "No se puede borrar el objeto de pronunciamiento: hay movimientos que lo usan"


def _buscar(session: Session, objeto_id: int) -> ObjetoPronunciamiento:
    objeto = session.get(ObjetoPronunciamiento, objeto_id)
    if not objeto:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Objeto de pronunciamiento no encontrado")
    return objeto


def _verificar_descripcion_libre(
    session: Session, descripcion: str, excepto_id: int | None = None
) -> None:
    stmt = select(ObjetoPronunciamiento).where(ObjetoPronunciamiento.descripcion == descripcion)
    if excepto_id is not None:
        stmt = stmt.where(ObjetoPronunciamiento.id != excepto_id)
    if session.exec(stmt).first():
        raise HTTPException(status.HTTP_409_CONFLICT, DESCRIPCION_DUPLICADA)


def _commit(session: Session) -> None:
    """Commit que traduce la violación del UNIQUE (carrera entre dos requests) a 409."""
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, DESCRIPCION_DUPLICADA) from e


@router.get("", response_model=list[ObjetoPronunciamientoOut])
def listar_objetos(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ObjetoPronunciamiento]:
    stmt = (
        select(ObjetoPronunciamiento)
        .order_by(ObjetoPronunciamiento.descripcion)
        .limit(limit)
        .offset(offset)
    )
    if q:
        stmt = stmt.where(ObjetoPronunciamiento.descripcion.ilike(f"%{q}%"))  # type: ignore[attr-defined]
    return list(session.exec(stmt).all())


@router.post("", response_model=ObjetoPronunciamientoOut, status_code=status.HTTP_201_CREATED)
def crear_objeto(
    data: ObjetoPronunciamientoCreate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> ObjetoPronunciamiento:
    _verificar_descripcion_libre(session, data.descripcion)
    objeto = ObjetoPronunciamiento(descripcion=data.descripcion)
    session.add(objeto)
    audit(session, "objeto_pronunciamiento.created", objeto, descripcion=objeto.descripcion)
    _commit(session)
    session.refresh(objeto)
    return objeto


@router.get("/{objeto_id}", response_model=ObjetoPronunciamientoOut)
def obtener_objeto(
    objeto_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> ObjetoPronunciamiento:
    return _buscar(session, objeto_id)


@router.patch("/{objeto_id}", response_model=ObjetoPronunciamientoOut)
def actualizar_objeto(
    objeto_id: int,
    data: ObjetoPronunciamientoUpdate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> ObjetoPronunciamiento:
    objeto = _buscar(session, objeto_id)
    cambios = data.model_dump(exclude_unset=True, exclude_none=True)
    if "descripcion" in cambios:
        _verificar_descripcion_libre(session, cambios["descripcion"], excepto_id=objeto_id)
    for campo, valor in cambios.items():
        setattr(objeto, campo, valor)
    objeto.updated_at = utcnow()
    session.add(objeto)
    audit(session, "objeto_pronunciamiento.updated", objeto, campos=sorted(cambios))
    _commit(session)
    session.refresh(objeto)
    return objeto


@router.delete("/{objeto_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_objeto(
    objeto_id: int,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> None:
    objeto = _buscar(session, objeto_id)
    audit(session, "objeto_pronunciamiento.deleted", objeto, descripcion=objeto.descripcion)
    session.delete(objeto)
    try:
        session.commit()
    except IntegrityError as e:
        # FK RESTRICT desde movimientoexpediente.
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, EN_USO) from e
