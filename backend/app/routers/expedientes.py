"""Endpoints de expedientes (listado, detalle, crear, actualizar, borrar y consultas a PUMA).

Sin ownership: cualquier usuario logueado puede crear, editar y borrar.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.auth import get_current_user
from app.db import get_session
from app.models import Expediente, User, utcnow
from app.puma.client import PumaClient, get_puma_client
from app.puma.http import llamar_puma, persona_puma
from app.schemas import ExpedienteCreate, ExpedienteOut, ExpedienteUpdate

router = APIRouter(prefix="/expedientes", tags=["expedientes"])

PUMA_DUPLICADO = "Ya existe un expediente con ese ID de PUMA"


def _buscar(session: Session, expediente_id: int) -> Expediente:
    expediente = session.get(Expediente, expediente_id)
    if not expediente:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    return expediente


def _puma_en_uso(session: Session, puma: UUID, excluir_id: int | None = None) -> bool:
    stmt = select(Expediente).where(Expediente.id_expediente_puma == puma)
    if excluir_id is not None:
        stmt = stmt.where(Expediente.id != excluir_id)
    return session.exec(stmt).first() is not None


def _commit_o_409(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as e:
        # Carrera entre el chequeo y el commit: el índice UNIQUE es la garantía real.
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, PUMA_DUPLICADO) from e


@router.get("", response_model=list[ExpedienteOut])
def listar_expedientes(
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
    # Repetible (?id_expediente_puma=a&id_expediente_puma=b): así una página de PUMA sabe en
    # una sola consulta cuáles de sus expedientes ya tienen expediente local.
    id_expediente_puma: list[UUID] | None = Query(None),
    limit: int = 50,
    offset: int = 0,
) -> list[Expediente]:
    stmt = (
        select(Expediente)
        .order_by(Expediente.fecha_creacion.desc())  # type: ignore[attr-defined]
        .limit(limit)
        .offset(offset)
    )
    if id_expediente_puma:
        stmt = stmt.where(Expediente.id_expediente_puma.in_(id_expediente_puma))  # type: ignore[attr-defined]
    return list(session.exec(stmt).all())


@router.post("", response_model=ExpedienteOut, status_code=status.HTTP_201_CREATED)
def crear_expediente(
    data: ExpedienteCreate,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Expediente:
    if _puma_en_uso(session, data.id_expediente_puma):
        raise HTTPException(status.HTTP_409_CONFLICT, PUMA_DUPLICADO)

    expediente = Expediente(id_expediente_puma=data.id_expediente_puma)
    session.add(expediente)
    _commit_o_409(session)
    session.refresh(expediente)
    return expediente


@router.get("/{expediente_id}", response_model=ExpedienteOut)
def obtener_expediente(
    expediente_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Expediente:
    return _buscar(session, expediente_id)


@router.get("/{expediente_id}/puma/detalle")
async def detalle_expediente_puma(
    response: Response,
    expediente_id: int,
    expand: str | None = None,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    """Consulta el detalle del expediente en PUMA como la persona del usuario logueado.

    `expand` admite p. ej. "intervinientes,computo_pena". La respuesta de PUMA se
    devuelve tal cual.
    """
    expediente = _buscar(session, expediente_id)
    return await llamar_puma(
        puma.detalle_expediente(
            str(expediente.id_expediente_puma), persona_puma(user), expand=expand
        ),
        response,
    )


@router.get("/{expediente_id}/puma/movimientos")
async def movimientos_expediente_puma(
    response: Response,
    expediente_id: int,
    expand: str | None = None,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    puma: PumaClient = Depends(get_puma_client),
) -> Any:
    """Consulta los movimientos del expediente en PUMA como la persona del usuario logueado.

    La respuesta de PUMA se devuelve tal cual.
    """
    expediente = _buscar(session, expediente_id)
    return await llamar_puma(
        puma.movimientos_expediente(
            str(expediente.id_expediente_puma), persona_puma(user), expand=expand
        ),
        response,
    )


@router.patch("/{expediente_id}", response_model=ExpedienteOut)
def actualizar_expediente(
    expediente_id: int,
    data: ExpedienteUpdate,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> Expediente:
    expediente = _buscar(session, expediente_id)
    cambios = data.model_dump(exclude_unset=True, exclude_none=True)

    nuevo_puma = cambios.get("id_expediente_puma")
    if nuevo_puma is not None and _puma_en_uso(session, nuevo_puma, excluir_id=expediente_id):
        raise HTTPException(status.HTTP_409_CONFLICT, PUMA_DUPLICADO)

    for k, v in cambios.items():
        setattr(expediente, k, v)
    expediente.updated_at = utcnow()
    session.add(expediente)
    _commit_o_409(session)
    session.refresh(expediente)
    return expediente


@router.delete("/{expediente_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_expediente(
    expediente_id: int,
    session: Session = Depends(get_session),
    _user: User = Depends(get_current_user),
) -> None:
    expediente = _buscar(session, expediente_id)
    session.delete(expediente)
    session.commit()
