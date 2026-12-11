"""Endpoints de escritos (CRUD + editor config + guardar/finalizar + descargar)."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, or_, select

from app.auth import get_current_user
from app.db import get_session
from app.models import Escrito, EscritoEvento, User
from app.onlyoffice import service, templates
from app.onlyoffice.client import OnlyOfficeClient, get_client
from app.paginacion import paginar

router = APIRouter(prefix="/escritos", tags=["escritos"])


# ---------- schemas ----------


class EscritoListOut(BaseModel):
    id: int
    referencia: str
    tipo: str
    asunto: str
    destinatario: str
    estado: str
    created_at: Any
    updated_at: Any
    finalizado_at: Any | None


class EscritoDetailOut(EscritoListOut):
    doc_key: str
    version: int
    sesion_activa: int
    finalizar_pendiente: int


class EventoOut(BaseModel):
    id: int
    momento: Any
    origen: str
    status: int | None
    detalle: str


class TipoOut(BaseModel):
    tipo: str
    nombre: str
    descripcion: str


class EditorConfigOut(BaseModel):
    api_js: str
    config: dict[str, Any]


class GuardarResult(BaseModel):
    ok: bool
    finalizado: bool
    detalle: str


class EstadoOut(BaseModel):
    estado: str
    finalizar_pendiente: bool


# ---------- helpers ----------


def _buscar_propio(session: Session, id: int, user: User) -> Escrito:
    esc = session.get(Escrito, id)
    if esc is None or esc.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el escrito.")
    return esc


# ---------- endpoints ----------


@router.get("/tipos", response_model=list[TipoOut])
def listar_tipos() -> list[TipoOut]:
    return [
        TipoOut(tipo=t, nombre=info["nombre"], descripcion=info["descripcion"])
        for t, info in templates.TIPOS.items()
    ]


@router.get("", response_model=list[EscritoListOut])
def listar(
    response: Response,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    q: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[Escrito]:
    """Escritos del usuario, del más reciente al más viejo. `q` busca en referencia, asunto,
    tipo y destinatario. El total va en `X-Total-Count`."""
    stmt = (
        select(Escrito)
        .where(Escrito.user_id == user.id)
        # `id` desempata: con fechas iguales, el offset no repite ni saltea filas.
        .order_by(col(Escrito.updated_at).desc(), col(Escrito.id).desc())
    )
    if q and q.strip():
        patron = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                col(Escrito.referencia).ilike(patron),
                col(Escrito.asunto).ilike(patron),
                col(Escrito.tipo).ilike(patron),
                col(Escrito.destinatario).ilike(patron),
            )
        )
    return paginar(session, stmt, response, limit=limit, offset=offset)


@router.post("", response_model=EscritoDetailOut, status_code=status.HTTP_201_CREATED)
async def crear(
    tipo: str = Form(...),
    asunto: str = Form(..., min_length=1, max_length=100),
    destinatario: str = Form(..., min_length=1, max_length=100),
    archivo: UploadFile | None = File(None),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> Escrito:
    archivo_bytes: bytes | None = None
    archivo_ext: str | None = None
    archivo_nombre: str | None = None
    if archivo is not None and archivo.filename:
        archivo_nombre = archivo.filename
        archivo_ext = archivo.filename.rsplit(".", 1)[-1].lower()
        archivo_bytes = await archivo.read()
        if len(archivo_bytes) > 20 * 1024 * 1024:
            raise HTTPException(413, "Archivo demasiado grande (máx 20 MB).")

    try:
        return await service.crear_escrito(
            session,
            client,
            autor=user,
            tipo=tipo,
            asunto=asunto,
            destinatario=destinatario,
            archivo_bytes=archivo_bytes,
            archivo_ext=archivo_ext,
            archivo_nombre=archivo_nombre,
        )
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/{id}", response_model=EscritoDetailOut)
def obtener(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> Escrito:
    return _buscar_propio(session, id, user)


@router.get("/{id}/eventos", response_model=list[EventoOut])
def listar_eventos(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> list[EscritoEvento]:
    _buscar_propio(session, id, user)
    stmt = select(EscritoEvento).where(EscritoEvento.escrito_id == id).order_by(EscritoEvento.id)  # type: ignore[attr-defined]
    return list(session.exec(stmt).all())


@router.get("/{id}/editor-config", response_model=EditorConfigOut)
def editor_config(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> EditorConfigOut:
    esc = _buscar_propio(session, id, user)
    if esc.estado != "borrador":
        raise HTTPException(409, "El escrito ya está finalizado.")

    # Cancelar una finalización que haya quedado pendiente
    if esc.finalizar_pendiente == 1:
        esc.finalizar_pendiente = 0
        session.add(esc)
        session.commit()

    return EditorConfigOut(
        api_js=client.url_api_js(),
        config=client.configuracion_editor(esc, user),
    )


@router.post("/{id}/guardar", response_model=GuardarResult)
async def guardar(
    id: int,
    finalizar: bool = Form(False),
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> GuardarResult:
    esc = _buscar_propio(session, id, user)
    if esc.estado != "borrador":
        return GuardarResult(ok=True, finalizado=True, detalle="El escrito ya estaba finalizado")

    # Timeout en la espera
    try:
        async with asyncio.timeout(60):
            result = await service.guardar(session, client, esc, finalizar)
    except TimeoutError:
        raise HTTPException(504, "Timeout esperando confirmación de guardado") from None

    return GuardarResult(**result)


@router.get("/{id}/estado", response_model=EstadoOut)
def estado(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> EstadoOut:
    esc = _buscar_propio(session, id, user)
    return EstadoOut(estado=esc.estado, finalizar_pendiente=esc.finalizar_pendiente == 1)


@router.get("/{id}/descargar")
def descargar(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> FileResponse:
    esc = _buscar_propio(session, id, user)
    if esc.estado != "finalizado":
        raise HTTPException(404, "El escrito todavía no está finalizado.")
    ruta = service.ruta_archivo(esc)
    if not ruta.is_file():
        raise HTTPException(410, "Archivo no disponible.")
    return FileResponse(
        ruta,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=service.nombre_descarga(esc),
    )


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def borrar(
    id: int,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
) -> None:
    esc = _buscar_propio(session, id, user)
    if esc.estado == "finalizado":
        raise HTTPException(409, "No se puede borrar un escrito finalizado.")
    if esc.movimiento is not None:
        raise HTTPException(
            409, "No se puede borrar un escrito vinculado a un movimiento del expediente."
        )
    session.delete(esc)
    session.commit()
