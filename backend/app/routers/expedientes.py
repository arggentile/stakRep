"""Endpoints de expedientes (listado, detalle, crear, actualizar, borrar y consultas a PUMA).

Sin ownership: cualquier usuario logueado puede crear, editar y borrar.
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from app import adjuntos
from app.auth import get_current_user
from app.db import get_session
from app.models import Expediente, User, utcnow
from app.puma.client import PumaClient, get_puma_client
from app.puma.http import llamar_puma, persona_puma
from app.schemas import ExpedienteCreate, ExpedienteOut, ExpedienteUpdate

router = APIRouter(prefix="/expedientes", tags=["expedientes"])

PUMA_DUPLICADO = "Ya existe un expediente con ese ID de PUMA"
USUARIO_INEXISTENTE = "El usuario asignado no existe"

# Campos que se copian de PUMA (mismo nombre en la respuesta de PUMA y en el modelo).
CAMPOS_PUMA = ("caratula", "numero_expediente", "estado_expediente", "tipo_proceso")


def _texto(valor: Any) -> str | None:
    return valor.strip() or None if isinstance(valor, str) else None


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


def _validar_persona_asignada(session: Session, user_id: int | None) -> None:
    if user_id is not None and session.get(User, user_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, USUARIO_INEXISTENTE)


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
        .options(selectinload(Expediente.persona_asignada))  # type: ignore[arg-type]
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
    _validar_persona_asignada(session, data.id_persona_asignada)

    expediente = Expediente(
        id_expediente_puma=data.id_expediente_puma,
        **{campo: _texto(getattr(data, campo)) for campo in CAMPOS_PUMA},
        id_persona_asignada=data.id_persona_asignada,
        id_secretaria=data.id_secretaria,
    )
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
    datos = await llamar_puma(
        puma.detalle_expediente(
            str(expediente.id_expediente_puma), persona_puma(user), expand=expand
        ),
        response,
    )
    _sincronizar_puma(session, expediente, datos)
    return datos


def _sincronizar_puma(session: Session, expediente: Expediente, datos: Any) -> None:
    """Guarda los CAMPOS_PUMA que trajo el detalle si cambiaron.

    Un campo ausente o vacío en la respuesta conserva el valor guardado. No toca `updated_at`:
    no es una edición del usuario.
    """
    data = datos.get("data") if isinstance(datos, dict) and datos.get("success") else None
    if not isinstance(data, dict):
        return
    cambio = False
    for campo in CAMPOS_PUMA:
        valor = _texto(data.get(campo))
        if valor is not None and valor != getattr(expediente, campo):
            setattr(expediente, campo, valor)
            cambio = True
    if cambio:
        session.add(expediente)
        session.commit()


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
    cambios = data.model_dump(exclude_unset=True)
    # El ID de PUMA es obligatorio: `null` se ignora. Los demás campos admiten `null` (quitar).
    if cambios.get("id_expediente_puma", ...) is None:
        del cambios["id_expediente_puma"]
    if "id_persona_asignada" in cambios:
        _validar_persona_asignada(session, cambios["id_persona_asignada"])

    nuevo_puma = cambios.get("id_expediente_puma")
    if nuevo_puma is not None and _puma_en_uso(session, nuevo_puma, excluir_id=expediente_id):
        raise HTTPException(status.HTTP_409_CONFLICT, PUMA_DUPLICADO)

    if nuevo_puma is not None and nuevo_puma != expediente.id_expediente_puma:
        # Los datos copiados eran del expediente anterior; se recargan al consultar el detalle.
        for campo in CAMPOS_PUMA:
            setattr(expediente, campo, None)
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
    # Los vínculos caen por CASCADE; los adjuntos (filas y archivos) se borran acá.
    rutas = adjuntos.borrar(
        session, adjuntos.de_expediente_y_sus_movimientos(session, expediente_id)
    )
    session.delete(expediente)
    session.commit()
    adjuntos.borrar_archivos(rutas)
