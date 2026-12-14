"""Envíos a PUMA y su registro en `envio_puma`.

Todo lo que se manda a PUMA pasa por `enviar()`, que deja una fila en `envio_puma`:

1. Graba la fila como `pendiente` y hace commit **antes** de llamar: si el proceso muere a
   mitad del envío, queda el rastro (y un envío "colgado" en pendiente se ve en el listado).
2. Llama a PUMA.
3. Actualiza la fila a `enviado` o `error` con el status, la respuesta y el mensaje de PUMA,
   y hace commit. Recién después se propaga el error (el registro nunca se pierde).

El body enviado se guarda en `datos` sin el contenido de los archivos (base64): de cada archivo
queda nombre, tipo, tamaño y sha256 en `archivos`, para poder verificar qué se mandó.

Cada operación nueva (inicio de expediente, etc.) agrega su función `armar_*` y llama a
`enviar()` con su propio `operacion`: la tabla no cambia.
"""

from __future__ import annotations

import base64
import hashlib
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlmodel import Session, col, select

from app.audit.contexto import contexto_actual
from app.models import EnvioPuma, User, utcnow
from app.puma.client import ORIGEN_APLICACION, ROL_ORIGEN, PumaClient, PumaError, PumaRespuesta

# Operaciones
INGRESO_SIMPLE = "ingreso-simple"

# Estados
PENDIENTE = "pendiente"
ENVIADO = "enviado"
ERROR = "error"


class EnvioRechazadoError(PumaError):
    """PUMA respondió 2xx pero con `success: false` en el body."""


class YaEnviadoError(Exception):
    """El movimiento ya tiene un envío de esa operación enviado o en curso (409)."""


@dataclass(frozen=True)
class Resultado:
    """La fila registrada y, si PUMA no aceptó el envío, el error (la fila ya está en `error`)."""

    envio: EnvioPuma
    error: PumaError | None = None


@dataclass(frozen=True)
class Archivo:
    """Archivo a mandar dentro del JSON (en base64)."""

    nombre: str
    tipo: str
    contenido: bytes

    def metadatos(self, campo: str) -> dict[str, Any]:
        return {
            "campo": campo,
            "nombre": self.nombre,
            "tipo": self.tipo,
            "tamanio": len(self.contenido),
            "sha256": hashlib.sha256(self.contenido).hexdigest(),
        }

    def para_puma(self) -> dict[str, Any]:
        return {
            "nombre": self.nombre,
            "tipo": self.tipo,
            "contenido": base64.b64encode(self.contenido).decode("ascii"),
        }


@dataclass(frozen=True)
class IngresoSimple:
    """Datos del envío simple (campos de `IngresoSimpleForm` + lo que agregaba el controller)."""

    id_expediente_puma: uuid.UUID
    id_organismo: str  # de GET organismos-habilitados
    id_organismo_con_acceso: str
    id_tipo_movimiento: str  # `id_tipo_escrito` del form; de GET tipos-movimientos-by-organismo
    firmantes: list[uuid.UUID]  # `id_persona_puma` del form (multiple)
    descripcion: str
    pronto_despacho: bool
    archivo_firmado: Archivo  # `signed_file`
    adjuntos: list[Archivo]  # `archivos_adjuntos`


def armar_ingreso_simple(
    id_transaccion: uuid.UUID, persona_creacion: uuid.UUID, d: IngresoSimple
) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]:
    """Devuelve (body para PUMA, body para registrar, metadatos de los archivos).

    Port de `getArmarJsonFromPost`. Lo registrado es el mismo body con `Archivo` y
    `ArchivosAdjuntos` en null, como guardaba el Yii en `InicioExpedientePuma.json`.
    SUPUESTO: el formato de cada archivo (`Archivo.para_puma`) sale de
    `getArchivoFromSingleUploadedInstance`, que no se portó.
    """
    movimiento: dict[str, Any] = {
        "id_transaccion": str(id_transaccion),
        "rol_origen": ROL_ORIGEN,
        "id_expediente": str(d.id_expediente_puma),
        "id_organismo": d.id_organismo,
        "id_organismo_con_acceso": d.id_organismo_con_acceso,
        "id_persona_creacion": str(persona_creacion),
        "descripcion": d.descripcion,
        "id_tipo_movimiento": d.id_tipo_movimiento,
        "pronto_despacho": d.pronto_despacho,
    }
    firmantes = [{"id_persona": str(f)} for f in d.firmantes]
    body = {
        "origen_aplicacion": ORIGEN_APLICACION,
        "ExpedienteMovimiento": {**movimiento, "Archivo": d.archivo_firmado.para_puma()},
        "ArchivosAdjuntos": [a.para_puma() for a in d.adjuntos],
        "ExpedienteMovimientoFirmante": firmantes,
    }
    registrado = {
        "origen_aplicacion": ORIGEN_APLICACION,
        "ExpedienteMovimiento": {**movimiento, "Archivo": None},
        "ArchivosAdjuntos": None,
        "ExpedienteMovimientoFirmante": firmantes,
    }
    archivos = [d.archivo_firmado.metadatos("Archivo")] + [
        a.metadatos("ArchivosAdjuntos") for a in d.adjuntos
    ]
    return body, registrado, archivos


def id_expediente_movimiento(respuesta: Any) -> str | None:
    """Id del movimiento que creó PUMA (`data.id_expediente_movimiento`)."""
    data = respuesta.get("data") if isinstance(respuesta, dict) else None
    valor = data.get("id_expediente_movimiento") if isinstance(data, dict) else None
    return str(valor) if valor not in (None, "") else None


def envio_en_curso(session: Session, operacion: str, id_movimiento: uuid.UUID) -> EnvioPuma | None:
    """Envío de `operacion` ya enviado o pendiente para el movimiento (el Yii no reenviaba)."""
    return session.exec(
        select(EnvioPuma)
        .where(
            EnvioPuma.operacion == operacion,
            EnvioPuma.id_movimiento == id_movimiento,
            col(EnvioPuma.estado).in_([PENDIENTE, ENVIADO]),
        )
        .limit(1)
    ).first()


async def enviar(
    session: Session,
    *,
    operacion: str,
    user: User,
    llamar: Callable[[dict[str, Any]], Awaitable[PumaRespuesta]],
    body: dict[str, Any],
    datos: dict[str, Any],
    archivos: list[dict[str, Any]] | None = None,
    envio_id: uuid.UUID | None = None,
    id_expediente: int | None = None,
    id_expediente_puma: uuid.UUID | None = None,
    id_movimiento: uuid.UUID | None = None,
    id_escrito: int | None = None,
    id_puma: Callable[[Any], str | None] | None = None,
) -> Resultado:
    """Registra el envío, llama a PUMA con `llamar(body)` y deja el resultado en la fila.

    No levanta errores de PUMA: si no aceptó, la fila queda en `error` (con commit) y el
    `PumaError` (o `EnvioRechazadoError`, si respondió success=false) va en el resultado.
    `id_puma` extrae de la respuesta el id de lo que creó PUMA (se guarda en `id_puma`).
    """
    ctx = contexto_actual()
    envio = EnvioPuma(
        operacion=operacion,
        estado=PENDIENTE,
        user_id=user.id,
        id_expediente=id_expediente,
        id_expediente_puma=id_expediente_puma,
        id_movimiento=id_movimiento,
        id_escrito=id_escrito,
        request_id=ctx.request_id if ctx else None,
        datos=datos,
        archivos=archivos,
    )
    if envio_id is not None:
        envio.id = envio_id
    session.add(envio)
    session.commit()
    session.refresh(envio)

    error: PumaError | None = None
    try:
        r = await llamar(body)
    except PumaError as e:
        error = e
        envio.url = e.url
        envio.status_code = e.status_code
        envio.respuesta = e.respuesta
        envio.mensaje = e.mensaje_puma or str(e)
    else:
        envio.url = r.url
        envio.status_code = r.status_code
        envio.respuesta = r.datos
        if isinstance(r.datos, dict) and r.datos.get("success") is False:
            error = EnvioRechazadoError("PUMA rechazó el envío")
            error.url, error.status_code, error.respuesta = r.url, r.status_code, r.datos
            envio.mensaje = error.mensaje_puma or str(error)
        else:
            if isinstance(r.datos, dict):
                mensaje = r.datos.get("message")
                envio.mensaje = mensaje if isinstance(mensaje, str) else None
            if id_puma is not None:
                envio.id_puma = id_puma(r.datos)

    envio.estado = ERROR if error else ENVIADO
    envio.finalizado_at = utcnow()
    session.add(envio)
    session.commit()
    session.refresh(envio)
    return Resultado(envio, error)


async def enviar_ingreso_simple(
    session: Session,
    puma: PumaClient,
    *,
    user: User,
    persona: uuid.UUID,
    datos: IngresoSimple,
    id_expediente: int,
    id_movimiento: uuid.UUID | None = None,
    id_escrito: int | None = None,
    expand: str | None = None,
) -> Resultado:
    """`persona` es la del usuario que envía (`id_persona_creacion`).

    Como en el Yii, `id_transaccion` es el id del movimiento local (reintentar un envío fallido
    del mismo movimiento manda la misma transacción); sin movimiento, el id del envío. El
    `expand` no se registra en `datos`: queda en la `url`.
    """
    envio_id = uuid.uuid4()
    body, registrado, archivos = armar_ingreso_simple(id_movimiento or envio_id, persona, datos)
    return await enviar(
        session,
        operacion=INGRESO_SIMPLE,
        user=user,
        llamar=lambda b: puma.ingreso_simple(b, expand=expand),
        body=body,
        datos=registrado,
        archivos=archivos,
        envio_id=envio_id,
        id_expediente=id_expediente,
        id_expediente_puma=datos.id_expediente_puma,
        id_movimiento=id_movimiento,
        id_escrito=id_escrito,
        id_puma=id_expediente_movimiento,
    )
