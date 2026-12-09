"""Ciclo de vida del escrito. Port de services/EscritoService.php.

Códigos de status del callback de ONLYOFFICE:
  1 hay usuarios editando
  2 sesión terminó, hay versión definitiva
  3 sesión terminó, ONLYOFFICE no pudo armar el archivo
  4 sesión terminó sin cambios
  6 guardado forzado con sesión activa
  7 falló un guardado forzado
"""

from __future__ import annotations

import asyncio
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlmodel import Session

from app.config import settings
from app.models import Escrito, EscritoEvento, User
from app.onlyoffice import templates as plantillas
from app.onlyoffice.client import OnlyOfficeClient, OnlyOfficeError

# Segundos que "Finalizar" espera el aviso del guardado forzado
ESPERA_GUARDADO_SEG = 25.0

# Formatos importables que ONLYOFFICE puede convertir a docx
FORMATOS_IMPORTABLES = {"docx", "doc", "rtf"}


# --- utilidades ---


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def _fecha_larga(d: datetime) -> str:
    """'02 de diciembre de 2026', sin depender del locale del contenedor."""
    return f"{d.day:02d} de {MESES[d.month - 1]} de {d.year}"


def _nueva_clave(escrito_id: int) -> str:
    return f"esc{escrito_id}-{secrets.token_hex(8)}"


def _ruta_archivo(escrito: Escrito) -> Path:
    return Path(settings.ESCRITOS_DIR) / str(escrito.id) / "escrito.docx"


def _nombre_descarga(escrito: Escrito) -> str:
    import re

    asunto = re.sub(r"[^\w\s_.-]+", " ", escrito.asunto, flags=re.UNICODE).strip()
    return f"{escrito.referencia} - {asunto}.docx".strip()


def _evento(
    session: Session, escrito: Escrito, origen: str, detalle: str, status: int | None = None
) -> None:
    ev = EscritoEvento(
        escrito_id=escrito.id,  # type: ignore[arg-type]
        momento=_utcnow(),
        origen=origen,
        status=status,
        detalle=detalle,
    )
    session.add(ev)
    session.commit()


def _texto_respuesta(codigo: int) -> str:
    return {
        0: "aceptada",
        1: "no hay una sesión abierta con esa clave",
        2: "URL de avisos incorrecta",
        3: "error interno de ONLYOFFICE",
        4: "sin cambios desde el último guardado",
        5: "orden incorrecta",
        6: "token no válido",
    }.get(codigo, "sin respuesta")


def _texto_forcesave(tipo: int) -> str:
    return {
        0: "pedido por la app",
        1: "botón Guardar del editor",
        2: "temporizador de ONLYOFFICE",
        3: "envío de formulario",
    }.get(tipo, "origen desconocido")


# --- crear ---


async def crear_escrito(
    session: Session,
    client: OnlyOfficeClient,
    *,
    autor: User,
    tipo: str,
    asunto: str,
    destinatario: str,
    post_id: int | None = None,
    archivo_bytes: bytes | None = None,
    archivo_ext: str | None = None,
    archivo_nombre: str | None = None,
) -> Escrito:
    """Crea un escrito desde plantilla o desde un documento existente importado."""
    if not plantillas.tipo_valido(tipo):
        raise ValueError(f"Tipo inválido: {tipo}")

    # Si subieron un archivo, lo convertimos ANTES de tocar la DB.
    importado: bytes | None = None
    if archivo_bytes is not None:
        if not archivo_ext or archivo_ext.lower() not in FORMATOS_IMPORTABLES:
            raise ValueError(f"Extensión no permitida: {archivo_ext}")
        tmp = Path(settings.ESCRITOS_DIR) / ".tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        tmp_path = tmp / f"import_{secrets.token_hex(8)}.{archivo_ext}"
        tmp_path.write_bytes(archivo_bytes)
        try:
            importado = await client.convertir(str(tmp_path), archivo_ext.lower(), "docx")
        finally:
            tmp_path.unlink(missing_ok=True)

    # Insert inicial para obtener el id
    escrito = Escrito(
        user_id=autor.id,  # type: ignore[arg-type]
        tipo=tipo,
        asunto=asunto,
        destinatario=destinatario,
        post_id=post_id,
        estado="borrador",
        referencia="",  # se completa con el id abajo
        doc_key="",
    )
    session.add(escrito)
    session.commit()
    session.refresh(escrito)

    escrito.referencia = f"ESC-{_utcnow().year}-{escrito.id:04d}"
    escrito.doc_key = _nueva_clave(escrito.id)  # type: ignore[arg-type]
    session.add(escrito)
    session.commit()

    ruta = _ruta_archivo(escrito)
    ruta.parent.mkdir(parents=True, exist_ok=True)

    if importado is not None:
        ruta.write_bytes(importado)
        origen = f"Creado desde el documento «{archivo_nombre}», convertido a .docx por ONLYOFFICE"
    else:
        plantillas.completar(
            tipo,
            {
                "organismo": settings.APP_ORGANISMO,
                "referencia": escrito.referencia,
                "fecha": _fecha_larga(_utcnow()),
                "destinatario": destinatario,
                "asunto": asunto,
                "autor": autor.name,
                "cargo": "",
            },
            ruta,
        )
        origen = f"Creado desde la plantilla «{plantillas.nombre(tipo)}»"

    _evento(session, escrito, "app", origen)
    return escrito


# --- guardar ---


async def guardar(
    session: Session, client: OnlyOfficeClient, escrito: Escrito, finalizar: bool
) -> dict[str, Any]:
    """Pide forcesave y espera el callback con ese nonce."""
    nonce = secrets.token_hex(8)
    escrito.guardado_nonce = nonce
    session.add(escrito)
    session.commit()

    inicio = asyncio.get_event_loop().time()
    try:
        resp = await client.comando({"c": "forcesave", "key": escrito.doc_key, "userdata": nonce})
        codigo = int(resp.get("error", -1))
    except (OnlyOfficeError, Exception) as e:  # noqa: BLE001
        codigo = -1
        _evento(session, escrito, "orden", f"forcesave → error: {e}")
    else:
        _evento(
            session,
            escrito,
            "orden",
            f"forcesave → respuesta {codigo} ({_texto_respuesta(codigo)})",
        )

    if codigo == 0:
        guardado = await _esperar_guardado(session, escrito, nonce)
    elif codigo == 4:
        guardado = True  # sin cambios, lo almacenado está al día
    elif codigo == 1:
        session.refresh(escrito)
        guardado = escrito.sesion_activa == 0
    else:
        guardado = False

    ms = int((asyncio.get_event_loop().time() - inicio) * 1000)

    if not guardado:
        if finalizar:
            escrito.finalizar_pendiente = 1
            session.add(escrito)
            session.commit()
        _evento(
            session,
            escrito,
            "app",
            f"Guardado sin confirmar tras {ms} ms; se espera guardado normal al cerrar editor",
        )
        return {"ok": False, "finalizado": False, "detalle": "Guardado sin confirmar"}

    _evento(session, escrito, "app", f"Guardado confirmado en {ms} ms")
    if finalizar:
        await finalizar_escrito(session, client, escrito)

    return {"ok": True, "finalizado": finalizar, "detalle": f"Guardado en {ms} ms"}


async def _esperar_guardado(session: Session, escrito: Escrito, nonce: str) -> bool:
    limite = asyncio.get_event_loop().time() + ESPERA_GUARDADO_SEG
    while asyncio.get_event_loop().time() < limite:
        session.refresh(escrito)
        if escrito.guardado_nonce_ok == nonce:
            return True
        await asyncio.sleep(0.15)
    return False


# --- callback: procesar aviso ---


async def procesar_aviso(
    session: Session, client: OnlyOfficeClient, escrito: Escrito, aviso: dict[str, Any]
) -> None:
    status = int(aviso.get("status", 0))
    clave = str(aviso.get("key", ""))

    if clave != escrito.doc_key:
        _evento(
            session,
            escrito,
            "onlyoffice",
            "Ignorado: corresponde a una sesión de edición anterior",
            status,
        )
        return

    if status == 1:
        editando = bool(aviso.get("users"))
        escrito.sesion_activa = 1 if editando else 0
        session.add(escrito)
        session.commit()
        _evento(
            session,
            escrito,
            "onlyoffice",
            "Usuario editando" if editando else "Sin usuarios editando",
            status,
        )

    elif status == 2:
        if escrito.estado == "borrador":
            bytes_ = await _almacenar(session, client, escrito, str(aviso.get("url", "")))
            detalle = f"Sesión cerrada: versión definitiva guardada ({bytes_} bytes)"
        else:
            detalle = "Sesión cerrada; el escrito ya estaba finalizado, no se modifica"
        escrito.sesion_activa = 0
        escrito.doc_key = _nueva_clave(escrito.id)  # type: ignore[arg-type]
        session.add(escrito)
        session.commit()
        _evento(session, escrito, "onlyoffice", detalle, status)
        await _finalizar_si_pendiente(session, client, escrito)

    elif status == 4:
        escrito.sesion_activa = 0
        session.add(escrito)
        session.commit()
        _evento(session, escrito, "onlyoffice", "Sesión cerrada sin cambios", status)
        await _finalizar_si_pendiente(session, client, escrito)

    elif status == 6:
        tipo = int(aviso.get("forcesavetype", -1))
        nonce = str(aviso.get("userdata", ""))
        if escrito.estado == "borrador":
            bytes_ = await _almacenar(session, client, escrito, str(aviso.get("url", "")))
            _evento(
                session,
                escrito,
                "onlyoffice",
                f"Guardado forzado ({_texto_forcesave(tipo)}): {bytes_} bytes",
                status,
            )
        else:
            _evento(
                session,
                escrito,
                "onlyoffice",
                "Guardado forzado ignorado: el escrito ya estaba finalizado",
                status,
            )
        if nonce:
            escrito.guardado_nonce_ok = nonce
            session.add(escrito)
            session.commit()

    elif status in (3, 7):
        _evento(session, escrito, "onlyoffice", "ONLYOFFICE informó un error de guardado", status)

    else:
        _evento(session, escrito, "onlyoffice", "Aviso con estado desconocido", status)


# --- finalizar ---


async def finalizar_escrito(session: Session, client: OnlyOfficeClient, escrito: Escrito) -> None:
    escrito.estado = "finalizado"
    escrito.finalizado_at = _utcnow()
    escrito.finalizar_pendiente = 0
    escrito.updated_at = _utcnow()
    session.add(escrito)
    session.commit()
    _evento(session, escrito, "app", "Escrito finalizado")

    if escrito.sesion_activa == 1:
        try:
            resp = await client.comando({"c": "drop", "key": escrito.doc_key})
            codigo = int(resp.get("error", -1))
            _evento(
                session, escrito, "orden", f"drop → respuesta {codigo} ({_texto_respuesta(codigo)})"
            )
        except OnlyOfficeError as e:
            _evento(session, escrito, "orden", f"drop → error: {e}")


async def _finalizar_si_pendiente(
    session: Session, client: OnlyOfficeClient, escrito: Escrito
) -> None:
    if escrito.finalizar_pendiente == 1 and escrito.estado == "borrador":
        await finalizar_escrito(session, client, escrito)


async def _almacenar(session: Session, client: OnlyOfficeClient, escrito: Escrito, url: str) -> int:
    if not url:
        raise OnlyOfficeError("El aviso de ONLYOFFICE no trae la URL del archivo.")

    bytes_ = await client.descargar_archivo(url)
    destino = _ruta_archivo(escrito)
    destino.parent.mkdir(parents=True, exist_ok=True)

    # Escritura atómica: temp + rename
    temp = destino.with_suffix(f".{secrets.token_hex(4)}.tmp")
    temp.write_bytes(bytes_)
    temp.replace(destino)

    escrito.version = escrito.version + 1
    escrito.updated_at = _utcnow()
    session.add(escrito)
    session.commit()

    return len(bytes_)


# --- helpers públicos usados por routers ---


def ruta_archivo(escrito: Escrito) -> Path:
    return _ruta_archivo(escrito)


def nombre_descarga(escrito: Escrito) -> str:
    return _nombre_descarga(escrito)


def registrar_evento(session: Session, escrito: Escrito, detalle: str) -> None:
    """Deja un evento de origen "app" en el log del escrito (lo usan otros dominios)."""
    _evento(session, escrito, "app", detalle)


def descartar_escrito(session: Session, escrito: Escrito) -> None:
    """Borra un escrito recién creado y su archivo (para deshacer un alta que falló a medias).

    Solo para borradores: un escrito finalizado es inmutable.
    """
    if escrito.estado != "borrador":
        raise ValueError("No se puede descartar un escrito finalizado.")
    ruta = _ruta_archivo(escrito)
    ruta.unlink(missing_ok=True)
    try:
        ruta.parent.rmdir()
    except OSError:
        pass  # quedó otro archivo (p. ej. versiones): se deja la carpeta
    session.delete(escrito)
    session.commit()
