"""Lógica de los movimientos de expediente.

Los routers traducen las excepciones de acá a HTTP: `NoEncontradoError` → 404 y `ConflictoError` → 409.
Todo vínculo o desvínculo de un escrito queda en su log (`EscritoEvento`).
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select
from sqlmodel.sql.expression import SelectOfScalar

from app import adjuntos
from app.models import (
    CriterioActuacion,
    Escrito,
    EstadoMovimiento,
    Expediente,
    MovimientoExpediente,
    ObjetoPronunciamiento,
    Tematica,
    User,
    utcnow,
)
from app.onlyoffice import service as escritos_service
from app.onlyoffice.client import OnlyOfficeClient

ESCRITO_EN_USO = "El escrito ya está vinculado a otro movimiento"

# Columna del movimiento → (modelo del catálogo, mensaje si no existe).
_CATALOGOS: dict[str, tuple[type, str]] = {
    "id_objeto_pronunciamiento": (ObjetoPronunciamiento, "Objeto de pronunciamiento no encontrado"),
    "id_tematica": (Tematica, "Temática no encontrada"),
    "id_criterio_actuacion": (CriterioActuacion, "Criterio de actuación no encontrado"),
}


class NoEncontradoError(Exception):
    pass


class ConflictoError(Exception):
    pass


@dataclass
class DatosEscrito:
    """Datos para crear el escrito de un movimiento (mismos que `POST /escritos`)."""

    tipo: str
    asunto: str
    id_destinatario: int
    archivo_bytes: bytes | None = None
    archivo_ext: str | None = None
    archivo_nombre: str | None = None


# ---------- consultas ----------


def buscar(session: Session, movimiento_id: UUID) -> MovimientoExpediente:
    movimiento = session.get(MovimientoExpediente, movimiento_id)
    if not movimiento:
        raise NoEncontradoError("Movimiento no encontrado")
    return movimiento


def consulta(
    *, id_expediente: int | None = None, id_estado: UUID | None = None
) -> SelectOfScalar[MovimientoExpediente]:
    """Movimientos filtrados, del más reciente al más viejo (sin paginar)."""
    stmt = (
        select(MovimientoExpediente)
        # estado y escrito van en la respuesta: se cargan en una consulta aparte cada uno.
        .options(
            selectinload(MovimientoExpediente.estado),  # type: ignore[arg-type]
            selectinload(MovimientoExpediente.escrito),  # type: ignore[arg-type]
            selectinload(MovimientoExpediente.destinatario),  # type: ignore[arg-type]
            selectinload(MovimientoExpediente.expediente),  # type: ignore[arg-type]
            selectinload(MovimientoExpediente.objeto_pronunciamiento),  # type: ignore[arg-type]
            selectinload(MovimientoExpediente.tematica),  # type: ignore[arg-type]
            selectinload(MovimientoExpediente.criterio_actuacion),  # type: ignore[arg-type]
        )
        # `id` desempata: con fechas iguales, la paginación por offset no repite ni saltea filas.
        .order_by(
            MovimientoExpediente.fecha_creacion.desc(),  # type: ignore[attr-defined]
            MovimientoExpediente.id,
        )
    )
    if id_expediente is not None:
        stmt = stmt.where(MovimientoExpediente.id_expediente == id_expediente)
    if id_estado is not None:
        stmt = stmt.where(MovimientoExpediente.id_estado == id_estado)
    return stmt


def a_detalle(movimiento: MovimientoExpediente, user: User) -> dict[str, Any]:
    """Arma la respuesta con el estado y un resumen del escrito.

    De un escrito ajeno no se muestra el asunto (en /escritos, ni siquiera existe para el resto).
    """
    escrito = movimiento.escrito
    resumen_escrito = None
    if escrito is not None:
        propio = escrito.user_id == user.id
        resumen_escrito = {
            "id": escrito.id,
            "referencia": escrito.referencia,
            "estado": escrito.estado,
            "asunto": escrito.asunto if propio else None,
            "propio": propio,
        }
    estado = movimiento.estado
    destinatario = movimiento.destinatario
    expediente = movimiento.expediente
    return {
        **movimiento.model_dump(),
        "estado": {"id": estado.id, "nombre": estado.nombre} if estado else None,
        "escrito": resumen_escrito,
        "destinatario": {"id": destinatario.id, "name": destinatario.name}
        if destinatario
        else None,
        "expediente": {
            "id": expediente.id,
            "numero_expediente": expediente.numero_expediente,
            "caratula": expediente.caratula,
        }
        if expediente
        else None,
        "objeto_pronunciamiento": _item_catalogo(movimiento.objeto_pronunciamiento),
        "tematica": _item_catalogo(movimiento.tematica),
        "criterio_actuacion": _item_catalogo(movimiento.criterio_actuacion),
    }


def _item_catalogo(item: ObjetoPronunciamiento | Tematica | CriterioActuacion | None) -> Any:
    return {"id": item.id, "descripcion": item.descripcion} if item else None


# ---------- validaciones ----------


def _validar_referencias(
    session: Session,
    user: User,
    cambios: dict[str, Any],
    excluir_id: UUID | None = None,
) -> Escrito | None:
    """Verifica el expediente, el estado y el escrito de `cambios`. Devuelve el escrito, si hay."""
    if "id_expediente" in cambios and not session.get(Expediente, cambios["id_expediente"]):
        raise NoEncontradoError("Expediente no encontrado")
    if "id_estado" in cambios and not session.get(EstadoMovimiento, cambios["id_estado"]):
        raise NoEncontradoError("Estado no encontrado")
    if cambios.get("id_destinatario") is not None:
        _buscar_destinatario(session, cambios["id_destinatario"])
    for columna, (modelo, mensaje) in _CATALOGOS.items():
        if cambios.get(columna) is not None and not session.get(modelo, cambios[columna]):
            raise NoEncontradoError(mensaje)

    id_escrito = cambios.get("id_escrito")
    if id_escrito is None:
        return None
    escrito = session.get(Escrito, id_escrito)
    # Un escrito ajeno se trata como inexistente (misma convención que /escritos).
    if escrito is None or escrito.user_id != user.id:
        raise NoEncontradoError("No existe el escrito.")
    stmt = select(MovimientoExpediente).where(MovimientoExpediente.id_escrito == id_escrito)
    if excluir_id is not None:
        stmt = stmt.where(MovimientoExpediente.id != excluir_id)
    if session.exec(stmt).first() is not None:
        raise ConflictoError(ESCRITO_EN_USO)
    return escrito


def _buscar_destinatario(session: Session, id_destinatario: int) -> User:
    destinatario = session.get(User, id_destinatario)
    if destinatario is None:
        raise NoEncontradoError("Destinatario no encontrado")
    return destinatario


def _copiar_datos_escrito(cambios: dict[str, Any], escrito: Escrito | None) -> None:
    """Al vincular un escrito existente, completa tipo y asunto que no vinieron (o son null).

    El destinatario no: en el escrito es texto libre, en el movimiento es un usuario.
    """
    if escrito is None:
        return
    if cambios.get("tipo_escrito") is None:
        cambios["tipo_escrito"] = escrito.tipo
    if cambios.get("asunto") is None:
        cambios["asunto"] = escrito.asunto


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as e:
        # Carrera entre el chequeo y el commit: el índice UNIQUE de id_escrito es la garantía.
        session.rollback()
        raise ConflictoError(ESCRITO_EN_USO) from e


def _evento_vinculo(session: Session, escrito: Escrito, movimiento: MovimientoExpediente) -> None:
    escritos_service.registrar_evento(
        session,
        escrito,
        f"Vinculado al movimiento «{movimiento.descripcion[:80]}» "
        f"del expediente #{movimiento.id_expediente}",
    )


# ---------- escritura ----------


def crear(session: Session, user: User, datos: dict[str, Any]) -> MovimientoExpediente:
    escrito = _validar_referencias(session, user, datos)
    _copiar_datos_escrito(datos, escrito)
    movimiento = MovimientoExpediente(**datos)
    session.add(movimiento)
    _commit(session)
    session.refresh(movimiento)
    if escrito is not None:
        _evento_vinculo(session, escrito, movimiento)
    return movimiento


def actualizar(
    session: Session, user: User, movimiento: MovimientoExpediente, cambios: dict[str, Any]
) -> MovimientoExpediente:
    nuevo_escrito = _validar_referencias(session, user, cambios, excluir_id=movimiento.id)
    if nuevo_escrito is not None and nuevo_escrito.id != movimiento.id_escrito:
        _copiar_datos_escrito(cambios, nuevo_escrito)
    escrito_anterior = movimiento.escrito if "id_escrito" in cambios else None

    for k, v in cambios.items():
        setattr(movimiento, k, v)
    movimiento.updated_at = utcnow()
    session.add(movimiento)
    _commit(session)
    session.refresh(movimiento)

    if escrito_anterior is not None and escrito_anterior.id != movimiento.id_escrito:
        escritos_service.registrar_evento(
            session,
            escrito_anterior,
            f"Desvinculado del movimiento del expediente #{movimiento.id_expediente}",
        )
    if nuevo_escrito is not None and (
        escrito_anterior is None or escrito_anterior.id != nuevo_escrito.id
    ):
        _evento_vinculo(session, nuevo_escrito, movimiento)
    return movimiento


def borrar(session: Session, movimiento: MovimientoExpediente) -> None:
    """Borra el movimiento. El escrito vinculado (si hay) queda, con el desvínculo en su log."""
    escrito = movimiento.escrito
    id_expediente = movimiento.id_expediente
    rutas = adjuntos.borrar(session, adjuntos.de_movimiento(session, movimiento.id))
    session.delete(movimiento)
    session.commit()
    adjuntos.borrar_archivos(rutas)
    if escrito is not None:
        escritos_service.registrar_evento(
            session,
            escrito,
            f"Desvinculado: se borró su movimiento del expediente #{id_expediente}",
        )


async def _crear_escrito(
    session: Session, client: OnlyOfficeClient, user: User, datos: DatosEscrito
) -> Escrito:
    """Crea el escrito. En el escrito (y en la plantilla) el destinatario es el nombre."""
    destinatario = _buscar_destinatario(session, datos.id_destinatario)
    return await escritos_service.crear_escrito(
        session,
        client,
        autor=user,
        tipo=datos.tipo,
        asunto=datos.asunto,
        destinatario=destinatario.name,
        archivo_bytes=datos.archivo_bytes,
        archivo_ext=datos.archivo_ext,
        archivo_nombre=datos.archivo_nombre,
    )


async def _vincular_o_descartar(
    session: Session,
    escrito: Escrito,
    movimiento: MovimientoExpediente,
    datos: DatosEscrito,
) -> MovimientoExpediente:
    """Guarda el movimiento con el escrito recién creado; si falla, borra el escrito."""
    movimiento.id_escrito = escrito.id
    movimiento.tipo_escrito = datos.tipo
    movimiento.asunto = datos.asunto
    movimiento.id_destinatario = datos.id_destinatario
    movimiento.updated_at = utcnow()
    session.add(movimiento)
    try:
        _commit(session)
    except Exception:
        session.rollback()
        escritos_service.descartar_escrito(session, escrito)
        raise
    session.refresh(movimiento)
    _evento_vinculo(session, escrito, movimiento)
    return movimiento


async def crear_con_escrito(
    session: Session,
    client: OnlyOfficeClient,
    user: User,
    datos: dict[str, Any],
    escrito: DatosEscrito,
) -> MovimientoExpediente:
    """Crea el escrito (plantilla o documento importado) y el movimiento que lo registra.

    Primero se valida todo lo del movimiento, así un error de datos no deja un escrito huérfano.
    """
    # Los datos del escrito salen de `escrito`, no de `datos`.
    datos = {
        k: v
        for k, v in datos.items()
        if k not in ("id_escrito", "tipo_escrito", "asunto", "id_destinatario")
    }
    _validar_referencias(session, user, datos)
    nuevo = await _crear_escrito(session, client, user, escrito)  # ValueError si datos inválidos
    return await _vincular_o_descartar(session, nuevo, MovimientoExpediente(**datos), escrito)


async def agregar_escrito(
    session: Session,
    client: OnlyOfficeClient,
    user: User,
    movimiento: MovimientoExpediente,
    escrito: DatosEscrito,
) -> MovimientoExpediente:
    """Crea un escrito nuevo y lo vincula a un movimiento que todavía no tenía."""
    if movimiento.id_escrito is not None:
        raise ConflictoError("El movimiento ya tiene un escrito")
    nuevo = await _crear_escrito(session, client, user, escrito)
    return await _vincular_o_descartar(session, nuevo, movimiento, escrito)
