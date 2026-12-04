"""CRUD de movimientos de expediente.

Sin ownership, igual que los expedientes: cualquier usuario logueado puede crear, editar y
borrar. La excepción es el escrito vinculado (`id_escrito`): tiene que ser del usuario.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import get_current_user
from app.db import get_session
from app.models import Escrito, EstadoMovimiento, Expediente, MovimientoExpediente, User, utcnow
from app.schemas import (
    MovimientoExpedienteCreate,
    MovimientoExpedienteOut,
    MovimientoExpedienteUpdate,
)

router = APIRouter(prefix="/movimientos-expediente", tags=["movimientos-expediente"])

ESCRITO_EN_USO = "El escrito ya está vinculado a otro movimiento"


def _buscar(session: Session, movimiento_id: UUID) -> MovimientoExpediente:
    movimiento = session.get(MovimientoExpediente, movimiento_id)
    if not movimiento:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movimiento no encontrado")
    return movimiento


def _validar_referencias(
    session: Session,
    user: User,
    cambios: dict,
    excluir_id: UUID | None = None,
) -> None:
    """Verifica que existan el expediente, el estado y el escrito que vienen en `cambios`."""
    if "id_expediente" in cambios and not session.get(Expediente, cambios["id_expediente"]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    if "id_estado" in cambios and not session.get(EstadoMovimiento, cambios["id_estado"]):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Estado no encontrado")

    id_escrito = cambios.get("id_escrito")
    if id_escrito is None:
        return
    escrito = session.get(Escrito, id_escrito)
    # Un escrito ajeno se trata como inexistente (misma convención que /escritos).
    if escrito is None or escrito.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el escrito.")
    stmt = select(MovimientoExpediente).where(MovimientoExpediente.id_escrito == id_escrito)
    if excluir_id is not None:
        stmt = stmt.where(MovimientoExpediente.id != excluir_id)
    if session.exec(stmt).first() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, ESCRITO_EN_USO)


def _commit_o_409(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as e:
        # Carrera entre el chequeo y el commit: el índice UNIQUE de id_escrito es la garantía.
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, ESCRITO_EN_USO) from e


@router.get("", response_model=list[MovimientoExpedienteOut])
def listar_movimientos(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
    id_expediente: int | None = None,
    id_estado: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[MovimientoExpediente]:
    stmt = (
        select(MovimientoExpediente)
        .order_by(MovimientoExpediente.fecha_creacion.desc())  # type: ignore[attr-defined]
        .limit(limit)
        .offset(offset)
    )
    if id_expediente is not None:
        stmt = stmt.where(MovimientoExpediente.id_expediente == id_expediente)
    if id_estado is not None:
        stmt = stmt.where(MovimientoExpediente.id_estado == id_estado)
    return list(session.exec(stmt).all())


@router.post("", response_model=MovimientoExpedienteOut, status_code=status.HTTP_201_CREATED)
def crear_movimiento(
    data: MovimientoExpedienteCreate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> MovimientoExpediente:
    valores = data.model_dump()
    _validar_referencias(session, user, valores)
    movimiento = MovimientoExpediente(**valores)
    session.add(movimiento)
    _commit_o_409(session)
    session.refresh(movimiento)
    return movimiento


@router.get("/{movimiento_id}", response_model=MovimientoExpedienteOut)
def obtener_movimiento(
    movimiento_id: UUID,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> MovimientoExpediente:
    return _buscar(session, movimiento_id)


@router.patch("/{movimiento_id}", response_model=MovimientoExpedienteOut)
def actualizar_movimiento(
    movimiento_id: UUID,
    data: MovimientoExpedienteUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> MovimientoExpediente:
    movimiento = _buscar(session, movimiento_id)
    cambios = data.model_dump(exclude_unset=True)
    _validar_referencias(session, user, cambios, excluir_id=movimiento_id)

    for k, v in cambios.items():
        setattr(movimiento, k, v)
    movimiento.updated_at = utcnow()
    session.add(movimiento)
    _commit_o_409(session)
    session.refresh(movimiento)
    return movimiento


@router.delete("/{movimiento_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_movimiento(
    movimiento_id: UUID,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> None:
    movimiento = _buscar(session, movimiento_id)
    session.delete(movimiento)
    session.commit()
