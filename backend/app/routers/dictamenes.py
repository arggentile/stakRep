"""Dictámenes: número (nro/año, único) asignado a un escrito finalizado, uno por escrito.

El dueño de un dictamen es el dueño de su escrito: uno ajeno devuelve 404, como en escritos.
Cada alta, cambio o baja deja un evento en el log del escrito (la fila del escrito no se toca).
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.audit import audit
from app.auth import get_current_user
from app.db import get_session
from app.models import Dictamen, Escrito, User, utcnow
from app.onlyoffice.service import registrar_evento
from app.schemas import DictamenCreate, DictamenOut, DictamenUpdate

router = APIRouter(prefix="/dictamenes", tags=["dictamenes"])

ESCRITO_CON_DICTAMEN = "El escrito ya tiene un dictamen"


def _numero_duplicado(anio: int, nro: int) -> str:
    return f"Ya existe el dictamen {nro}/{anio}"


def _buscar_propio(session: Session, dictamen_id: int, user: User) -> Dictamen:
    dictamen = session.get(Dictamen, dictamen_id)
    if dictamen is None or dictamen.escrito is None or dictamen.escrito.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el dictamen.")
    return dictamen


def _escrito_disponible(
    session: Session, user: User, escrito_id: int, excepto_id: int | None = None
) -> Escrito:
    """El escrito tiene que ser del usuario, estar finalizado (o firmado: solo se firman
    finalizados) y no tener otro dictamen."""
    escrito = session.get(Escrito, escrito_id)
    if escrito is None or escrito.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el escrito.")
    if escrito.estado != "finalizado":
        raise HTTPException(
            status.HTTP_409_CONFLICT, "El escrito tiene que estar finalizado para tener dictamen"
        )
    if escrito.dictamen is not None and escrito.dictamen.id != excepto_id:
        raise HTTPException(status.HTTP_409_CONFLICT, ESCRITO_CON_DICTAMEN)
    return escrito


def _verificar_numero_libre(
    session: Session, anio: int, nro: int, excepto_id: int | None = None
) -> None:
    stmt = select(Dictamen).where(Dictamen.anio == anio, Dictamen.nro_dictamen == nro)
    if excepto_id is not None:
        stmt = stmt.where(Dictamen.id != excepto_id)
    if session.exec(stmt).first():
        raise HTTPException(status.HTTP_409_CONFLICT, _numero_duplicado(anio, nro))


def _commit(session: Session, dictamen: Dictamen) -> None:
    """Commit que traduce a 409 la violación de un UNIQUE (carrera entre dos requests)."""
    try:
        session.commit()
    except IntegrityError as e:
        session.rollback()
        constraint = getattr(getattr(e.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_dictamen_anio_nro":
            detalle = _numero_duplicado(dictamen.anio, dictamen.nro_dictamen)
        else:
            detalle = ESCRITO_CON_DICTAMEN
        raise HTTPException(status.HTTP_409_CONFLICT, detalle) from e


def _texto(dictamen: Dictamen) -> str:
    return f"{dictamen.nro_dictamen}/{dictamen.anio}"


@router.get("", response_model=list[DictamenOut])
def listar_dictamenes(
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    anio: int | None = None,
    id_escrito: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[Dictamen]:
    stmt = (
        select(Dictamen)
        .join(Escrito)
        .where(Escrito.user_id == user.id)
        .order_by(Dictamen.anio.desc(), Dictamen.nro_dictamen.desc())  # type: ignore[attr-defined]
        .limit(limit)
        .offset(offset)
    )
    if anio is not None:
        stmt = stmt.where(Dictamen.anio == anio)
    if id_escrito is not None:
        stmt = stmt.where(Dictamen.id_escrito == id_escrito)
    return list(session.exec(stmt).all())


@router.post("", response_model=DictamenOut, status_code=status.HTTP_201_CREATED)
def crear_dictamen(
    data: DictamenCreate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Dictamen:
    escrito = _escrito_disponible(session, user, data.id_escrito)
    _verificar_numero_libre(session, data.anio, data.nro_dictamen)
    dictamen = Dictamen(**data.model_dump())
    session.add(dictamen)
    audit(session, "dictamen.created", dictamen, numero=_texto(dictamen), id_escrito=escrito.id)
    _commit(session, dictamen)
    session.refresh(dictamen)
    registrar_evento(session, escrito, f"Se le asignó el dictamen {_texto(dictamen)}")
    return dictamen


@router.get("/{dictamen_id}", response_model=DictamenOut)
def obtener_dictamen(
    dictamen_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Dictamen:
    return _buscar_propio(session, dictamen_id, user)


@router.patch("/{dictamen_id}", response_model=DictamenOut)
def actualizar_dictamen(
    dictamen_id: int,
    data: DictamenUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Dictamen:
    dictamen = _buscar_propio(session, dictamen_id, user)
    cambios: dict[str, Any] = data.model_dump(exclude_unset=True, exclude_none=True)
    escrito_anterior = dictamen.escrito
    assert escrito_anterior is not None  # lo garantiza _buscar_propio
    escrito_nuevo = escrito_anterior
    if cambios.get("id_escrito", dictamen.id_escrito) != dictamen.id_escrito:
        escrito_nuevo = _escrito_disponible(session, user, cambios["id_escrito"], dictamen.id)
    numero_anterior = _texto(dictamen)
    _verificar_numero_libre(
        session,
        cambios.get("anio", dictamen.anio),
        cambios.get("nro_dictamen", dictamen.nro_dictamen),
        excepto_id=dictamen.id,
    )

    for campo, valor in cambios.items():
        setattr(dictamen, campo, valor)
    dictamen.updated_at = utcnow()
    session.add(dictamen)
    audit(session, "dictamen.updated", dictamen, campos=sorted(cambios))
    _commit(session, dictamen)
    session.refresh(dictamen)

    if escrito_nuevo.id != escrito_anterior.id:
        registrar_evento(session, escrito_anterior, f"Se le quitó el dictamen {numero_anterior}")
        registrar_evento(session, escrito_nuevo, f"Se le asignó el dictamen {_texto(dictamen)}")
    elif _texto(dictamen) != numero_anterior:
        registrar_evento(
            session,
            escrito_nuevo,
            f"El dictamen {numero_anterior} pasó a ser {_texto(dictamen)}",
        )
    return dictamen


@router.delete("/{dictamen_id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar_dictamen(
    dictamen_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> None:
    dictamen = _buscar_propio(session, dictamen_id, user)
    escrito = dictamen.escrito
    assert escrito is not None
    numero = _texto(dictamen)
    audit(session, "dictamen.deleted", dictamen, numero=numero, id_escrito=escrito.id)
    session.delete(dictamen)
    session.commit()
    registrar_evento(session, escrito, f"Se le quitó el dictamen {numero}")
