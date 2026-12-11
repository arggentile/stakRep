"""Lógica de la firma digital de PDFs con un firmador externo.

Port de syncfirma (`services/CarpetaService.php`, `models/Carpeta.php` y las acciones de
`controllers/ApiController.php`). Equivalencias con el original:

  Carpeta (caché de Yii, 24 h)   -> CarpetaFirma + CarpetaFirmaDocumento (tablas)
  LegajoActo                     -> Escrito finalizado
  Multimedia (PDF en @archivos)  -> PDF generado del .docx con el converter de ONLYOFFICE
  SignedDocumentService          -> guardar_firmados(): valida y guarda una FirmaEscrito

El escrito finalizado es inmutable: firmar no toca su fila ni su .docx. Los PDF van en la
carpeta del escrito (`escrito.pdf` y `firmas/`), cada firma es una fila de `firma_escrito` y el
log del escrito recibe un `EscritoEvento` por cada paso.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select
from sqlmodel.sql.expression import SelectOfScalar

from app.audit import audit
from app.config import settings
from app.firma import tokens
from app.models import (
    CarpetaFirma,
    CarpetaFirmaDocumento,
    Escrito,
    FirmaEscrito,
    User,
    utcnow,
)
from app.onlyoffice import service as escritos_service
from app.onlyoffice.client import OnlyOfficeClient, OnlyOfficeError

# Estados de la carpeta. El API del firmador los informa con los nombres del original.
PENDIENTE = "pendiente"
COMPLETADA = "completada"
CANCELADA = "cancelada"
EXPIRADA = "expirada"
ESTADOS_SYNC = {
    PENDIENTE: "pending",
    COMPLETADA: "completed",
    CANCELADA: "expired",  # para el firmador una carpeta cancelada ya no existe
    EXPIRADA: "expired",
}

# Estados de cada documento de la carpeta.
DOC_PENDIENTE = "pendiente"
DOC_FIRMADO = "firmado"
DOC_ERROR = "error"

MAX_DOCUMENTOS = 50
MAGIC_PDF = b"%PDF-"


class NoEncontradoError(Exception):
    """Recurso inexistente o ajeno (404)."""


class ConflictoError(Exception):
    """El estado actual no permite la operación (409)."""


class ProhibidoError(Exception):
    """El token no corresponde a la carpeta o fue revocado (403)."""


# ----------------------------------------------------------------------------------------
# Archivos
# ----------------------------------------------------------------------------------------


def _carpeta_escrito(escrito_id: int) -> Path:
    return Path(settings.ESCRITOS_DIR) / str(escrito_id)


def ruta_pdf_base(escrito: Escrito) -> Path:
    """PDF sin firmar generado a partir del .docx finalizado."""
    return _carpeta_escrito(escrito.id) / "escrito.pdf"  # type: ignore[arg-type]


def ruta_firma(firma: FirmaEscrito) -> Path:
    return _carpeta_escrito(firma.escrito_id) / "firmas" / firma.archivo


def _escribir_atomico(destino: Path, contenido: bytes) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temp = destino.with_suffix(f".{secrets.token_hex(4)}.tmp")
    temp.write_bytes(contenido)
    temp.replace(destino)


async def asegurar_pdf(client: OnlyOfficeClient, escrito: Escrito) -> Path:
    """Devuelve el PDF base del escrito; si no existe lo genera con ONLYOFFICE.

    Como el escrito finalizado no cambia, el PDF se genera una sola vez y se reutiliza.
    """
    destino = ruta_pdf_base(escrito)
    if destino.is_file():
        return destino
    docx = escritos_service.ruta_archivo(escrito)
    if not docx.is_file():
        raise ConflictoError(f"El escrito {escrito.referencia} no tiene archivo .docx.")
    try:
        pdf = await client.convertir(str(docx), "docx", "pdf")
    except (OnlyOfficeError, Exception) as e:  # noqa: BLE001 (httpx, red, etc.)
        raise ConflictoError(f"No se pudo generar el PDF de {escrito.referencia}: {e}") from e
    if not pdf.startswith(MAGIC_PDF):
        raise ConflictoError(f"ONLYOFFICE no devolvió un PDF para {escrito.referencia}.")
    _escribir_atomico(destino, pdf)
    return destino


def ultima_firma(session: Session, escrito_id: int) -> FirmaEscrito | None:
    return session.exec(
        select(FirmaEscrito)
        .where(FirmaEscrito.escrito_id == escrito_id)
        .order_by(col(FirmaEscrito.id).desc())
    ).first()


def pdf_vigente(session: Session, escrito: Escrito) -> Path | None:
    """PDF que se le manda al firmador: el último firmado (para sumar firmas) o el base."""
    firma = ultima_firma(session, escrito.id)  # type: ignore[arg-type]
    if firma is not None and ruta_firma(firma).is_file():
        return ruta_firma(firma)
    base = ruta_pdf_base(escrito)
    return base if base.is_file() else None


# ----------------------------------------------------------------------------------------
# Carpetas (lado de la aplicación web, con el usuario logueado)
# ----------------------------------------------------------------------------------------


def _vencida(carpeta: CarpetaFirma) -> bool:
    return utcnow() > carpeta.expires_at


def actualizar_vencimiento(session: Session, carpeta: CarpetaFirma) -> CarpetaFirma:
    """Marca como expirada una carpeta pendiente vencida (como `CarpetaService::getCarpeta`)."""
    if carpeta.estado == PENDIENTE and _vencida(carpeta):
        carpeta.estado = EXPIRADA
        carpeta.updated_at = utcnow()
        session.add(carpeta)
        session.commit()
        session.refresh(carpeta)
    return carpeta


def obtener_carpeta(session: Session, carpeta_id: uuid.UUID | str) -> CarpetaFirma | None:
    try:
        cid = carpeta_id if isinstance(carpeta_id, uuid.UUID) else uuid.UUID(str(carpeta_id))
    except ValueError:
        return None
    carpeta = session.get(CarpetaFirma, cid)
    return actualizar_vencimiento(session, carpeta) if carpeta else None


def carpeta_propia(session: Session, carpeta_id: uuid.UUID, user: User) -> CarpetaFirma:
    carpeta = obtener_carpeta(session, carpeta_id)
    if carpeta is None or carpeta.user_id != user.id:
        raise NoEncontradoError("No existe la carpeta de firma.")
    return carpeta


def _en_carpeta_activa(session: Session, escrito_id: int) -> CarpetaFirma | None:
    stmt = (
        select(CarpetaFirma)
        .join(CarpetaFirmaDocumento)
        .where(
            CarpetaFirmaDocumento.escrito_id == escrito_id,
            CarpetaFirma.estado == PENDIENTE,
            CarpetaFirma.expires_at > utcnow(),
        )
    )
    return session.exec(stmt).first()


@dataclass
class CarpetaCreada:
    carpeta: CarpetaFirma
    token: str


async def crear_carpeta(
    session: Session, client: OnlyOfficeClient, user: User, escrito_ids: list[int]
) -> CarpetaCreada:
    """Arma la sesión de firma con los escritos elegidos (`actionCrearCarpeta`).

    Valida todo y genera los PDF antes de tocar la DB: si un escrito falla no queda una
    carpeta a medias.
    """
    ids = list(dict.fromkeys(escrito_ids))  # sin repetidos, respetando el orden
    if not ids:
        raise ValueError("Elegí al menos un escrito para firmar.")
    if len(ids) > MAX_DOCUMENTOS:
        raise ValueError(f"Se pueden firmar hasta {MAX_DOCUMENTOS} escritos por vez.")

    escritos: list[Escrito] = []
    for escrito_id in ids:
        escrito = session.get(Escrito, escrito_id)
        if escrito is None or escrito.user_id != user.id:
            raise NoEncontradoError(f"No existe el escrito {escrito_id}.")
        if escrito.estado != "finalizado":
            raise ConflictoError(
                f"El escrito {escrito.referencia} no está finalizado: solo se firman finalizados."
            )
        otra = _en_carpeta_activa(session, escrito_id)
        if otra is not None:
            raise ConflictoError(
                f"El escrito {escrito.referencia} ya está en una carpeta de firma pendiente."
            )
        escritos.append(escrito)

    for escrito in escritos:
        await asegurar_pdf(client, escrito)

    ahora = utcnow()
    carpeta = CarpetaFirma(
        user_id=user.id,  # type: ignore[arg-type]
        estado=PENDIENTE,
        created_at=ahora,
        updated_at=ahora,
        expires_at=ahora + timedelta(hours=settings.FIRMA_CARPETA_HORAS),
    )
    session.add(carpeta)
    for escrito in escritos:
        session.add(CarpetaFirmaDocumento(carpeta_id=carpeta.id, escrito_id=escrito.id))  # type: ignore[arg-type]

    emitido = tokens.emitir(user.id, carpeta.id, carpeta.expires_at, user.name)  # type: ignore[arg-type]
    carpeta.token_hash = emitido.hash
    carpeta.token_jti = emitido.jti
    audit(session, "firma.carpeta.created", carpeta, escritos=ids, jti=emitido.jti)
    session.commit()
    session.refresh(carpeta)

    for escrito in escritos:
        escritos_service.registrar_evento(
            session, escrito, f"Enviado a firmar (carpeta {str(carpeta.id)[:8]})"
        )
    return CarpetaCreada(carpeta=carpeta, token=emitido.token)


def reemitir_token(session: Session, carpeta: CarpetaFirma) -> str:
    """Emite un token nuevo: el hash cambia y el anterior deja de servir."""
    if carpeta.estado != PENDIENTE:
        raise ConflictoError("La carpeta ya no está pendiente de firma.")
    dueno = session.get(User, carpeta.user_id)
    emitido = tokens.emitir(
        carpeta.user_id, carpeta.id, carpeta.expires_at, dueno.name if dueno else ""
    )
    carpeta.token_hash = emitido.hash
    carpeta.token_jti = emitido.jti
    carpeta.token_revocado = False
    carpeta.updated_at = utcnow()
    session.add(carpeta)
    audit(session, "firma.token.reissued", carpeta, jti=emitido.jti)
    session.commit()
    session.refresh(carpeta)
    return emitido.token


def cancelar(session: Session, carpeta: CarpetaFirma) -> CarpetaFirma:
    """Cancela una carpeta pendiente y revoca su token (no existía en el original)."""
    if carpeta.estado != PENDIENTE:
        raise ConflictoError("Solo se puede cancelar una carpeta pendiente.")
    carpeta.estado = CANCELADA
    carpeta.token_revocado = True
    carpeta.updated_at = utcnow()
    session.add(carpeta)
    audit(session, "firma.carpeta.cancelled", carpeta)
    session.commit()
    session.refresh(carpeta)
    return carpeta


# ----------------------------------------------------------------------------------------
# API del firmador (token de firma, sin usuario logueado)
# ----------------------------------------------------------------------------------------


def validar_acceso(
    session: Session, identidad: tokens.IdentidadFirma, carpeta_id: str
) -> CarpetaFirma:
    """Port de `validateTokenAndCarpeta`: el JWT ya fue validado (firma, exp, aud); acá se
    controla que corresponda a la carpeta pedida.

    1. La carpeta existe, no venció y no está expirada/cancelada         -> si no, 404
    2. El `sub` del token es el dueño de la carpeta                        -> si no, 403
    3. El token es el último emitido para la carpeta (hash)                -> si no, 403
    4. El token no fue revocado (finalice-firma / cancelar)                -> si no, 403
    Además (no estaba en Yii): el claim `carpeta_id` tiene que ser el de la carpeta pedida.
    """
    carpeta = obtener_carpeta(session, carpeta_id)
    if carpeta is None or carpeta.estado in (EXPIRADA, CANCELADA):
        raise NoEncontradoError("La sesión de firma no existe o venció.")
    if str(identidad.user_id) != str(carpeta.user_id):
        raise ProhibidoError("El token no pertenece al dueño de la sesión de firma.")
    if identidad.carpeta_id is not None and identidad.carpeta_id != str(carpeta.id):
        raise ProhibidoError("El token es de otra sesión de firma.")
    if carpeta.token_hash and carpeta.token_hash != tokens.hash_token(identidad.token):
        raise ProhibidoError("Token de sesión inválido o reemplazado.")
    if carpeta.token_revocado:
        raise ProhibidoError("El token de la sesión fue revocado.")
    return carpeta


def _documentos(session: Session, carpeta: CarpetaFirma) -> list[CarpetaFirmaDocumento]:
    return list(
        session.exec(
            select(CarpetaFirmaDocumento)
            .where(CarpetaFirmaDocumento.carpeta_id == carpeta.id)
            .options(selectinload(CarpetaFirmaDocumento.escrito))  # type: ignore[arg-type]
            .order_by(col(CarpetaFirmaDocumento.id))
        ).all()
    )


def _nombre_pdf(base: str) -> str:
    """Nombre de archivo seguro (sin separadores de ruta) para mostrar en el firmador."""
    limpio = re.sub(r"[^\w.\-]+", "-", base).strip("-.") or "documento"
    return f"{limpio}.pdf"


def documentos_para_firmar(session: Session, carpeta: CarpetaFirma) -> list[dict[str, str]]:
    """`[{id, arch}]` con el PDF en base64 (`getDocumentsForSigning`). Solo si está pendiente;
    un documento sin PDF en disco se omite (como en Yii)."""
    if carpeta.estado != PENDIENTE:
        return []
    salida = []
    for doc in _documentos(session, carpeta):
        if doc.escrito is None:
            continue
        ruta = pdf_vigente(session, doc.escrito)
        if ruta is None:
            continue
        salida.append(
            {
                "id": str(doc.escrito_id),
                "arch": base64.b64encode(ruta.read_bytes()).decode(),
                # Opcional en el firmador PJRN: es el nombre que muestra en la lista.
                "nombre_archivo": _nombre_pdf(doc.escrito.referencia or str(doc.escrito_id)),
            }
        )
    audit(
        session,
        "firma.documentos.downloaded",
        carpeta,
        documentos=[d["id"] for d in salida],
    )
    session.commit()
    return salida


@dataclass
class Certificado:
    cn: str | None = None
    serial: str | None = None
    emisor: str | None = None
    huella: str | None = None

    def texto(self) -> str:
        if not self.cn:
            return "sin datos del certificado"
        partes = [f"CN={self.cn}"]
        if self.serial:
            partes.append(f"serie {self.serial}")
        return ", ".join(partes)


def _decodificar_pdf(arch: str) -> bytes:
    """Base64 -> bytes de un PDF firmado. ValueError con el motivo si no sirve."""
    try:
        contenido = base64.b64decode(arch, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("El PDF firmado no es base64 válido.") from e
    if len(contenido) > settings.FIRMA_MAX_MB * 1024 * 1024:
        raise ValueError(f"El PDF firmado supera los {settings.FIRMA_MAX_MB} MB.")
    if not contenido.startswith(MAGIC_PDF):
        raise ValueError("El archivo recibido no es un PDF.")
    if settings.FIRMA_EXIGIR_FIRMA_PDF and b"/ByteRange" not in contenido:
        raise ValueError("El PDF recibido no tiene ninguna firma digital.")
    return contenido


def _guardar_documento(
    session: Session,
    carpeta: CarpetaFirma,
    doc: CarpetaFirmaDocumento,
    contenido: bytes,
    cert: Certificado,
) -> FirmaEscrito:
    """Equivalente a `SignedDocumentService::processSignedDocument`: guarda el PDF firmado como
    una versión nueva y deja rastro en el escrito."""
    escrito = doc.escrito
    assert escrito is not None
    nombre = f"{utcnow():%Y%m%d%H%M%S}-{secrets.token_hex(4)}.pdf"
    firma = FirmaEscrito(
        escrito_id=escrito.id,  # type: ignore[arg-type]
        carpeta_id=carpeta.id,
        user_id=carpeta.user_id,
        archivo=nombre,
        sha256=hashlib.sha256(contenido).hexdigest(),
        tamanio=len(contenido),
        certificado_cn=cert.cn,
        certificado_serial=cert.serial,
        certificado_emisor=cert.emisor,
        certificado_huella=cert.huella,
    )
    _escribir_atomico(ruta_firma(firma), contenido)
    doc.estado = DOC_FIRMADO
    doc.error = None
    doc.firmado_at = utcnow()
    session.add(firma)
    session.add(doc)
    audit(session, "firma.documento.signed", firma, escrito_id=escrito.id, sha256=firma.sha256)
    session.commit()
    session.refresh(firma)
    escritos_service.registrar_evento(session, escrito, f"Firmado digitalmente ({cert.texto()})")
    return firma


def _sin_transicion() -> dict[str, Any]:
    """El original disparaba una transición de workflow del LegajoActo; acá no hay workflow.
    Se mantiene la forma de la respuesta para no romper al firmador."""
    return {
        "executed": False,
        "skipped": True,
        "previous_state": None,
        "new_state": None,
        "action_name": None,
        "error": None,
    }


def guardar_firmados(
    session: Session,
    carpeta: CarpetaFirma,
    pdfs: list[Any],
    cert: Certificado,
) -> tuple[dict[str, Any], int]:
    """Procesa los PDF firmados que sube el firmador (`actionGuardarFirmados`).

    Cada documento se procesa por separado: un error en uno no frena a los demás. Devuelve el
    cuerpo de la respuesta y el status HTTP: 400 solo si fallaron todos, 200 si alguno anduvo.
    """
    if cert.huella:
        carpeta.certificado_cn = cert.cn
        carpeta.certificado_serial = cert.serial
        carpeta.certificado_emisor = cert.emisor
        carpeta.certificado_huella = cert.huella
        session.add(carpeta)
    audit(
        session,
        "firma.certificado.received",
        carpeta,
        cn=cert.cn,
        serial=cert.serial,
        emisor=cert.emisor,
        huella=cert.huella,
    )
    session.commit()

    por_escrito = {str(d.escrito_id): d for d in _documentos(session, carpeta)}
    procesados = 0
    errores: list[str] = []
    resultados: dict[str, dict[str, Any]] = {}

    def fallo(doc_id: str | None, doc: CarpetaFirmaDocumento | None, motivo: str) -> None:
        errores.append(f"{doc_id or '?'}: {motivo}")
        if doc_id:
            resultados[doc_id] = {"status": "error", "error": motivo}
        if doc is not None:
            doc.estado = DOC_ERROR
            doc.error = motivo
            session.add(doc)
            session.commit()

    for item in pdfs:
        doc_id = str(item.get("id")) if isinstance(item, dict) and item.get("id") else None
        arch = item.get("arch") if isinstance(item, dict) else None
        if not doc_id or not arch:
            fallo(doc_id, None, "Falta el id del documento o el PDF firmado.")
            continue
        doc = por_escrito.get(doc_id)
        if doc is None:
            fallo(doc_id, None, "El documento no pertenece a la sesión de firma.")
            continue
        if doc.estado == DOC_FIRMADO:
            fallo(doc_id, None, "El documento ya fue firmado en esta sesión.")
            continue
        try:
            contenido = _decodificar_pdf(str(arch))
            firma = _guardar_documento(session, carpeta, doc, contenido, cert)
        except ValueError as e:
            fallo(doc_id, doc, str(e))
            continue
        except OSError as e:
            fallo(doc_id, doc, f"No se pudo guardar el PDF: {e}")
            continue
        procesados += 1
        resultados[doc_id] = {
            "status": "success",
            "signed_doc_saved": True,
            "escrito_id": doc.escrito_id,
            "firma_id": firma.id,
            "auto_transition": _sin_transicion(),
            "warning": None,
        }

    if procesados > 0:
        carpeta.estado = COMPLETADA
        carpeta.updated_at = utcnow()
        session.add(carpeta)
    audit(
        session,
        "firma.firmados.saved",
        carpeta,
        procesados=procesados,
        total=len(pdfs),
        errores=errores or None,
    )
    session.commit()
    session.refresh(carpeta)

    cuerpo = {
        "success": procesados > 0,
        "processed_count": procesados,
        "total_count": len(pdfs),
        "documents": resultados,
        "errors": errores or None,
        "carpeta_id": str(carpeta.id),
        "carpeta_status": ESTADOS_SYNC[carpeta.estado],
    }
    return cuerpo, (400 if errores and procesados == 0 else 200)


def finalizar(session: Session, carpeta: CarpetaFirma) -> None:
    """Cierra la sesión y revoca el token (`actionFinaliceFirma`)."""
    carpeta.estado = COMPLETADA
    carpeta.token_revocado = True
    carpeta.updated_at = utcnow()
    session.add(carpeta)
    audit(session, "firma.carpeta.finalized", carpeta)
    session.commit()


# ----------------------------------------------------------------------------------------
# Consultas para la pantalla
# ----------------------------------------------------------------------------------------


def documentos_de(session: Session, carpeta: CarpetaFirma) -> list[CarpetaFirmaDocumento]:
    return _documentos(session, carpeta)


def consulta_carpetas(user: User) -> SelectOfScalar[CarpetaFirma]:
    """Carpetas del usuario, de la más nueva a la más vieja (sin paginar). Al mostrarlas, pasá
    cada una por `actualizar_vencimiento`."""
    return (
        select(CarpetaFirma)
        .where(CarpetaFirma.user_id == user.id)
        .order_by(col(CarpetaFirma.created_at).desc(), col(CarpetaFirma.id))
    )


def firmas_de(session: Session, escrito_id: int) -> list[FirmaEscrito]:
    return list(
        session.exec(
            select(FirmaEscrito)
            .where(FirmaEscrito.escrito_id == escrito_id)
            .order_by(col(FirmaEscrito.id))
        ).all()
    )


def nombre_pdf(escrito: Escrito, firmado: bool) -> str:
    base = escritos_service.nombre_descarga(escrito).removesuffix(".docx")
    return f"{base}{' (firmado)' if firmado else ''}.pdf"
