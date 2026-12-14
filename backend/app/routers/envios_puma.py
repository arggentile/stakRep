"""Envíos a PUMA (ingreso simple) y consulta del registro único `envio_puma`.

Sin ownership, igual que expedientes y movimientos: cualquier usuario logueado puede enviar
y ver el historial. El envío se hace en nombre del usuario (su `id_persona_puma`). Lógica y
registro en `app.puma.envios`.
"""

import uuid
from typing import Annotated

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
from sqlmodel import Session, col, select

from app import adjuntos as adjuntos_service
from app.adjuntos import TIPOS_PERMITIDOS
from app.auth import get_current_user
from app.config import settings
from app.db import get_session
from app.firma import service as firma_service
from app.models import (
    Attachment,
    EnvioPuma,
    Escrito,
    Expediente,
    ExpedienteAdjunto,
    MovimientoAdjunto,
    MovimientoExpediente,
    User,
)
from app.paginacion import paginar
from app.puma import envios
from app.puma.client import PumaClient, get_puma_client
from app.puma.http import HEADER_ENVIO_PUMA, HEADER_URL_PUMA, error_envio, persona_puma
from app.schemas import EnvioPumaOut

router = APIRouter(prefix="/puma/envios", tags=["puma"])

MAGIC_PDF = b"%PDF-"
MAX_ADJUNTOS = 20


async def _leer(archivo: UploadFile, *, solo_pdf: bool) -> envios.Archivo:
    nombre = archivo.filename or "archivo"
    tipo = archivo.content_type or "application/octet-stream"
    if not solo_pdf and tipo not in TIPOS_PERMITIDOS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Tipo de archivo no permitido: {tipo}")
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    contenido = await archivo.read(max_bytes + 1)
    if len(contenido) > max_bytes:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"{nombre} supera el máximo de {settings.MAX_UPLOAD_MB} MB",
        )
    if not contenido:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{nombre} está vacío")
    if solo_pdf:
        if not contenido.startswith(MAGIC_PDF):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "El archivo firmado tiene que ser un PDF"
            )
        tipo = "application/pdf"
    return envios.Archivo(nombre=nombre, tipo=tipo, contenido=contenido)


def _texto(valor: str, mensaje: str) -> str:
    valor = valor.strip()
    if not valor:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, mensaje)
    return valor


def _pdf_firmado_del_escrito(
    session: Session, movimiento: MovimientoExpediente | None, user: User
) -> envios.Archivo:
    """Último PDF firmado del escrito del movimiento (si es del usuario)."""
    escrito = (
        session.get(Escrito, movimiento.id_escrito)
        if movimiento and movimiento.id_escrito
        else None
    )
    firma = (
        firma_service.ultima_firma(session, escrito.id)
        if escrito is not None and escrito.user_id == user.id
        else None
    )
    ruta = firma_service.ruta_firma(firma) if firma is not None else None
    if escrito is None or ruta is None or not ruta.is_file():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Subí el archivo firmado digitalmente (el movimiento no tiene un escrito tuyo firmado)",
        )
    return envios.Archivo(
        nombre=firma_service.nombre_pdf(escrito, firmado=True),
        tipo="application/pdf",
        contenido=ruta.read_bytes(),
    )


def _adjuntos_guardados(
    session: Session,
    ids: list[int],
    expediente: Expediente,
    movimiento: MovimientoExpediente | None,
) -> list[envios.Archivo]:
    """Adjuntos ya cargados en el movimiento o en el expediente."""
    if not ids:
        return []
    ids = list(dict.fromkeys(ids))
    del_expediente = select(ExpedienteAdjunto.id_attachment).where(
        ExpedienteAdjunto.id_expediente == expediente.id
    )
    permitidos = select(Attachment).where(col(Attachment.id).in_(ids))
    if movimiento is not None:
        del_movimiento = select(MovimientoAdjunto.id_attachment).where(
            MovimientoAdjunto.id_movimiento == movimiento.id
        )
        permitidos = permitidos.where(
            col(Attachment.id).in_(del_expediente) | col(Attachment.id).in_(del_movimiento)
        )
    else:
        permitidos = permitidos.where(col(Attachment.id).in_(del_expediente))
    encontrados = {a.id: a for a in session.exec(permitidos).all()}
    archivos = []
    for i in ids:
        adjunto = encontrados.get(i)
        ruta = adjuntos_service.ruta(adjunto) if adjunto is not None else None
        if adjunto is None or ruta is None or not ruta.is_file():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Adjunto no encontrado")
        archivos.append(
            envios.Archivo(
                nombre=adjunto.filename, tipo=adjunto.content_type, contenido=ruta.read_bytes()
            )
        )
    return archivos


@router.post("/ingreso-simple", response_model=EnvioPumaOut, status_code=status.HTTP_201_CREATED)
async def ingreso_simple(
    response: Response,
    id_expediente: Annotated[int, Form()],
    id_organismo: Annotated[str, Form(max_length=100)],
    id_tipo_movimiento: Annotated[str, Form(max_length=100)],
    signed_file: Annotated[UploadFile | None, File()] = None,
    id_organismo_con_acceso: Annotated[str | None, Form(max_length=100)] = None,
    id_persona_puma: Annotated[list[uuid.UUID] | None, Form()] = None,
    descripcion: Annotated[str, Form(max_length=2000)] = "",
    pronto_despacho: Annotated[bool, Form()] = False,
    id_movimiento: Annotated[uuid.UUID | None, Form()] = None,
    id_adjunto: Annotated[list[int] | None, Form()] = None,
    expand: Annotated[str | None, Form(max_length=200)] = None,
    archivos_adjuntos: Annotated[list[UploadFile] | None, File()] = None,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    puma: PumaClient = Depends(get_puma_client),
) -> EnvioPuma:
    """Envío simple a PUMA (port de `actionEnvioSimple` + `enviarIngresoSimple`).

    - `signed_file`: PDF firmado. Si no viene, el último PDF firmado del escrito del
      movimiento (como el Yii con el multimedia del movimiento), si el escrito es del usuario.
    - `id_persona_puma`: personas de PUMA que firman (repetible; se eligen con
      `/puma/empleados`). Sin firmantes, firma el usuario. `rol_origen` es siempre DEFENSOR.
    - `id_organismo_con_acceso`: si no viene, la secretaría del expediente.
    - `id_movimiento`: movimiento local que se presenta; da el `id_transaccion` y, si no viene
      `descripcion`, la suya. Un movimiento ya enviado no se reenvía (409).
    - Adjuntos: archivos nuevos (`archivos_adjuntos`) y/o ya cargados en el movimiento o el
      expediente (`id_adjunto`, repetible).

    Queda registrado en `envio_puma` aunque PUMA lo rechace; el id va en el header X-Envio-Puma.
    """
    persona = persona_puma(user)
    id_organismo = _texto(id_organismo, "Elegí un organismo")
    id_tipo_movimiento = _texto(id_tipo_movimiento, "Elegí un tipo de escrito")

    expediente = session.get(Expediente, id_expediente)
    if expediente is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    con_acceso = (id_organismo_con_acceso or "").strip() or (
        str(expediente.id_secretaria) if expediente.id_secretaria else ""
    )
    con_acceso = _texto(
        con_acceso, "Elegí el organismo con acceso (el expediente no tiene secretaría)"
    )

    movimiento = None
    id_escrito = None
    descripcion = descripcion.strip()
    if id_movimiento is not None:
        movimiento = session.get(MovimientoExpediente, id_movimiento)
        if movimiento is None or movimiento.id_expediente != expediente.id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "Movimiento no encontrado en ese expediente"
            )
        id_escrito = movimiento.id_escrito
        descripcion = descripcion or movimiento.descripcion
        if envios.envio_en_curso(session, envios.INGRESO_SIMPLE, id_movimiento):
            raise HTTPException(status.HTTP_409_CONFLICT, "Ese movimiento ya se envió a PUMA")

    nuevos = archivos_adjuntos or []
    if len(nuevos) + len(id_adjunto or []) > MAX_ADJUNTOS:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, f"Podés mandar hasta {MAX_ADJUNTOS} adjuntos"
        )
    firmantes = list(dict.fromkeys(id_persona_puma or [persona]))
    # Como el Yii: lo que sube el usuario tiene prioridad sobre el PDF del movimiento.
    archivo_firmado = (
        await _leer(signed_file, solo_pdf=True)
        if signed_file is not None and signed_file.filename
        else _pdf_firmado_del_escrito(session, movimiento, user)
    )
    adjuntos = _adjuntos_guardados(session, id_adjunto or [], expediente, movimiento)
    adjuntos += [await _leer(a, solo_pdf=False) for a in nuevos]

    datos = envios.IngresoSimple(
        id_expediente_puma=expediente.id_expediente_puma,
        id_organismo=id_organismo,
        id_organismo_con_acceso=con_acceso,
        id_tipo_movimiento=id_tipo_movimiento,
        firmantes=firmantes,
        descripcion=descripcion,
        pronto_despacho=pronto_despacho,
        archivo_firmado=archivo_firmado,
        adjuntos=adjuntos,
    )

    resultado = await envios.enviar_ingreso_simple(
        session,
        puma,
        user=user,
        persona=persona,
        datos=datos,
        id_expediente=expediente.id,
        id_movimiento=id_movimiento,
        id_escrito=id_escrito,
        expand=expand,
    )
    envio = resultado.envio
    if resultado.error is not None:
        raise error_envio(resultado.error, str(envio.id))
    response.headers[HEADER_ENVIO_PUMA] = str(envio.id)
    if envio.url:
        response.headers[HEADER_URL_PUMA] = envio.url
    return envio


@router.get("", response_model=list[EnvioPumaOut])
def listar(
    response: Response,
    operacion: str | None = None,
    estado: str | None = None,
    id_expediente: int | None = None,
    id_movimiento: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[EnvioPuma]:
    """Historial de envíos a PUMA, del más nuevo al más viejo (total en X-Total-Count)."""
    stmt = select(EnvioPuma)
    if operacion:
        stmt = stmt.where(EnvioPuma.operacion == operacion)
    if estado:
        stmt = stmt.where(EnvioPuma.estado == estado)
    if id_expediente is not None:
        stmt = stmt.where(EnvioPuma.id_expediente == id_expediente)
    if id_movimiento is not None:
        stmt = stmt.where(EnvioPuma.id_movimiento == id_movimiento)
    stmt = stmt.order_by(col(EnvioPuma.created_at).desc())
    return paginar(session, stmt, response, limit=limit, offset=offset)


@router.get("/{envio_id}", response_model=EnvioPumaOut)
def detalle(
    envio_id: uuid.UUID,
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> EnvioPuma:
    envio = session.get(EnvioPuma, envio_id)
    if envio is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Envío no encontrado")
    return envio
