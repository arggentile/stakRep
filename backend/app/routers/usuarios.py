"""Usuarios: listado para elegir (cualquier usuario logueado) y administración (solo admins)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import get_current_admin, get_current_user
from app.db import get_session
from app.models import User

router = APIRouter(prefix="/usuarios", tags=["usuarios"])

PERSONA_EN_USO = "Esa persona de PUMA ya está asignada a otro usuario"


class PersonaPumaIn(BaseModel):
    """`null` desasigna la persona."""

    id_persona_puma: UUID | None


class UsuarioPumaOut(BaseModel):
    id: int
    email: str
    name: str
    id_persona_puma: UUID | None


class UsuarioOpcion(BaseModel):
    id: int
    name: str


@router.get("", response_model=list[UsuarioOpcion])
def listar_usuarios(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> list[User]:
    """Usuarios para elegir en un selector (p. ej. la persona asignada de un expediente).

    Solo expone id y nombre: no el email ni datos de PUMA.
    """
    return list(session.exec(select(User).order_by(User.name, User.id)).all())


@router.put("/{user_id}/persona-puma", response_model=UsuarioPumaOut)
def asignar_persona_puma(
    user_id: int,
    data: PersonaPumaIn,
    session: Session = Depends(get_session),
    _admin: User = Depends(get_current_admin),
) -> User:
    user = session.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuario no encontrado")

    if data.id_persona_puma is not None:
        otro = session.exec(
            select(User).where(User.id_persona_puma == data.id_persona_puma, User.id != user_id)
        ).first()
        if otro:
            raise HTTPException(status.HTTP_409_CONFLICT, PERSONA_EN_USO)

    user.id_persona_puma = data.id_persona_puma
    session.add(user)
    try:
        session.commit()
    except IntegrityError as e:
        # Carrera entre el chequeo y el commit: el índice UNIQUE es la garantía real.
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, PERSONA_EN_USO) from e
    session.refresh(user)
    return user
