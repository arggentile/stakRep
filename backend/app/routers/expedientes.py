"""Endpoints de expedientes (listado, detalle, crear, borrar).

Sin ownership: cualquier usuario logueado puede crear y borrar.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import get_current_user
from app.db import get_session
from app.models import Expediente, User
from app.schemas import ExpedienteCreate, ExpedienteOut

router = APIRouter(prefix="/expedientes", tags=["expedientes"])


def _buscar(session: Session, expediente_id: int) -> Expediente:
    expediente = session.get(Expediente, expediente_id)
    if not expediente:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    return expediente


@router.get("", response_model=list[ExpedienteOut])
def listar_expedientes(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
    id_expediente_puma: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Expediente]:
    stmt = (
        select(Expediente)
        .order_by(Expediente.fecha_creacion.desc())  # type: ignore[attr-defined]
        .limit(limit)
        .offset(offset)
    )
    if id_expediente_puma is not None:
        stmt = stmt.where(Expediente.id_expediente_puma == id_expediente_puma)
    return list(session.exec(stmt).all())


@router.post("", response_model=ExpedienteOut, status_code=status.HTTP_201_CREATED)
def crear_expediente(
    data: ExpedienteCreate,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Expediente:
    existe = session.exec(
        select(Expediente).where(Expediente.id_expediente_puma == data.id_expediente_puma)
    ).first()
    if existe:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un expediente con ese ID de PUMA")

    expediente = Expediente(id_expediente_puma=data.id_expediente_puma)
    session.add(expediente)
    try:
        session.commit()
    except IntegrityError as e:
        # Carrera entre el chequeo y el insert: el índice UNIQUE es la garantía real.
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ya existe un expediente con ese ID de PUMA"
        ) from e
    session.refresh(expediente)
    return expediente


@router.get("/{expediente_id}", response_model=ExpedienteOut)
def obtener_expediente(
    expediente_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Expediente:
    return _buscar(session, expediente_id)


@router.delete("/{expediente_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_expediente(
    expediente_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> None:
    expediente = _buscar(session, expediente_id)
    session.delete(expediente)
    session.commit()
