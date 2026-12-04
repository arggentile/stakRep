"""Estados posibles de un movimiento de expediente.

Cualquier usuario logueado los lista (para elegir uno al crear un movimiento); solo un admin
los crea.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import get_current_admin, get_current_user
from app.db import get_session
from app.models import EstadoMovimiento, User
from app.schemas import EstadoMovimientoCreate, EstadoMovimientoOut

router = APIRouter(prefix="/estados-movimiento", tags=["estados-movimiento"])

NOMBRE_DUPLICADO = "Ya existe un estado con ese nombre"


@router.get("", response_model=list[EstadoMovimientoOut])
def listar_estados(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> list[EstadoMovimiento]:
    stmt = select(EstadoMovimiento).order_by(EstadoMovimiento.nombre)
    return list(session.exec(stmt).all())


@router.post("", response_model=EstadoMovimientoOut, status_code=status.HTTP_201_CREATED)
def crear_estado(
    data: EstadoMovimientoCreate,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> EstadoMovimiento:
    nombre = data.nombre.strip()
    if session.exec(select(EstadoMovimiento).where(EstadoMovimiento.nombre == nombre)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, NOMBRE_DUPLICADO)
    estado = EstadoMovimiento(nombre=nombre)
    session.add(estado)
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NOMBRE_DUPLICADO) from e
    session.refresh(estado)
    return estado
