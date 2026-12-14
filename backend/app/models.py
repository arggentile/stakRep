"""Modelos de base de datos: usuarios, adjuntos, escritos, expedientes, firma y auditoría."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, Relationship, SQLModel


def utcnow() -> datetime:
    """Devuelve el UTC actual con timezone info (TZ-aware).
    SQLModel exige datetimes con TZ para columnas DateTime; si querés
    naive storage, anotar los campos con NaiveDatetime.
    """
    return datetime.now(timezone.utc)


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True, max_length=255)
    name: str = Field(max_length=100)
    password_hash: str
    # Persona asociada en PUMA; se usa como id_persona en las consultas a su API.
    id_persona_puma: uuid.UUID | None = Field(default=None, unique=True, index=True)
    # Habilita endpoints de administración (p. ej. asignar id_persona_puma).
    is_admin: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)


class Attachment(SQLModel, table=True):
    """Archivo subido. Se vincula a expedientes y movimientos con `ExpedienteAdjunto` y
    `MovimientoAdjunto` (ver app/adjuntos.py)."""

    id: int | None = Field(default=None, primary_key=True)
    filename: str = Field(max_length=255)  # nombre original
    stored_name: str = Field(unique=True, max_length=255)  # nombre en disco
    content_type: str = Field(max_length=100)
    size: int  # bytes
    created_at: datetime = Field(default_factory=utcnow)


class Escrito(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    tipo: str = Field(max_length=20)
    referencia: str = Field(max_length=50, default="")
    asunto: str = Field(max_length=200)
    destinatario: str = Field(max_length=200)
    estado: str = Field(default="borrador", max_length=20)
    doc_key: str = Field(default="", max_length=128)
    version: int = Field(default=0)
    sesion_activa: int = Field(default=0)
    guardado_nonce: str | None = Field(default=None, max_length=32)
    guardado_nonce_ok: str | None = Field(default=None, max_length=32)
    finalizar_pendiente: int = Field(default=0)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    finalizado_at: datetime | None = Field(default=None)

    # passive_deletes="all": el ORM no toca el movimiento al borrar el escrito; la FK
    # (ON DELETE RESTRICT) es la que impide borrar un escrito registrado en un movimiento.
    # Optional[...] y no "X | None": SQLAlchemy no resuelve una unión dentro del string.
    movimiento: Optional["MovimientoExpediente"] = Relationship(  # noqa: UP045
        back_populates="escrito",
        passive_deletes="all",
        sa_relationship_kwargs={"uselist": False},
    )
    # Igual que movimiento: la FK (ON DELETE RESTRICT) impide borrar un escrito con dictamen.
    dictamen: Optional["Dictamen"] = Relationship(  # noqa: UP045
        back_populates="escrito",
        passive_deletes="all",
        sa_relationship_kwargs={"uselist": False},
    )


class EscritoEvento(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    escrito_id: int = Field(foreign_key="escrito.id", index=True, ondelete="CASCADE")
    momento: datetime = Field(default_factory=utcnow)
    origen: str = Field(max_length=20)  # "onlyoffice" | "orden" | "app"
    status: int | None = Field(default=None)
    detalle: str


class Expediente(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    id_expediente_puma: uuid.UUID = Field(unique=True, index=True)
    # Copias de datos de PUMA (ver CAMPOS_PUMA en routers/expedientes.py): se guardan al crear
    # desde "Mis expedientes en PUMA" y se actualizan cada vez que se consulta el detalle.
    caratula: str | None = Field(default=None, sa_type=Text)
    numero_expediente: str | None = Field(default=None, sa_type=Text)
    estado_expediente: str | None = Field(default=None, sa_type=Text)  # estado de trámite
    tipo_proceso: str | None = Field(default=None, sa_type=Text)
    # Usuario del sistema asignado al expediente.
    id_persona_asignada: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    # Secretaría de PUMA (la tabla vive en PUMA: sin FK local).
    id_secretaria: uuid.UUID | None = Field(default=None, index=True)
    fecha_creacion: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    persona_asignada: Optional["User"] = Relationship()

    # passive_deletes: el borrado de los movimientos lo hace la FK (ON DELETE CASCADE).
    movimientos: list["MovimientoExpediente"] = Relationship(
        back_populates="expediente", passive_deletes=True
    )


class EstadoMovimiento(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    nombre: str = Field(max_length=100, unique=True)

    movimientos: list["MovimientoExpediente"] = Relationship(back_populates="estado")


class MovimientoExpediente(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    id_expediente: int = Field(foreign_key="expediente.id", index=True, ondelete="CASCADE")
    id_estado: uuid.UUID = Field(foreign_key="estadomovimiento.id", index=True, ondelete="RESTRICT")
    descripcion: str = Field(max_length=2000)
    # La elige el usuario (fecha del movimiento), no es el momento de alta del registro.
    fecha_creacion: datetime = Field(sa_type=DateTime(timezone=True))
    # UNIQUE: un escrito puede estar en un solo movimiento (relación uno a uno).
    id_escrito: int | None = Field(
        default=None, foreign_key="escrito.id", unique=True, index=True, ondelete="RESTRICT"
    )
    # Copias de los datos del escrito (tipo, asunto) y destinatario como usuario del sistema.
    # Se completan al crear el escrito desde el movimiento; NULL si no tiene escrito.
    tipo_escrito: str | None = Field(default=None, max_length=20)
    asunto: str | None = Field(default=None, max_length=200)
    id_destinatario: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    # Secretaría = organismo de PUMA (sin FK local). La descripción es una copia para mostrarla
    # sin consultar PUMA; se guarda junto con el id al elegirla en el autocompletar.
    id_secretaria: uuid.UUID | None = Field(default=None, index=True)
    secretaria: str | None = Field(default=None, sa_type=Text)
    # Catálogos (opcionales). RESTRICT: un ítem en uso no se puede borrar del catálogo.
    id_objeto_pronunciamiento: int | None = Field(
        default=None, foreign_key="objeto_pronunciamiento.id", index=True, ondelete="RESTRICT"
    )
    id_tematica: int | None = Field(
        default=None, foreign_key="tematica.id", index=True, ondelete="RESTRICT"
    )
    id_criterio_actuacion: int | None = Field(
        default=None, foreign_key="criterio_actuacion.id", index=True, ondelete="RESTRICT"
    )
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))

    expediente: Expediente | None = Relationship(back_populates="movimientos")
    estado: EstadoMovimiento | None = Relationship(back_populates="movimientos")
    escrito: Escrito | None = Relationship(back_populates="movimiento")
    destinatario: Optional["User"] = Relationship()  # noqa: UP045
    objeto_pronunciamiento: Optional["ObjetoPronunciamiento"] = Relationship()  # noqa: UP045
    tematica: Optional["Tematica"] = Relationship()  # noqa: UP045
    criterio_actuacion: Optional["CriterioActuacion"] = Relationship()  # noqa: UP045


class AuditEntry(SQLModel, table=True):
    """Un request HTTP que escribe (POST/PUT/PATCH/DELETE). Lo graba `app.audit.middleware`."""

    id: int | None = Field(default=None, primary_key=True)
    request_id: uuid.UUID = Field(unique=True, index=True)
    created_at: datetime = Field(
        default_factory=utcnow, sa_type=DateTime(timezone=True), index=True
    )
    # NULL: request anónimo (login, callbacks de ONLYOFFICE) o usuario ya borrado.
    user_id: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    method: str = Field(max_length=10)
    path: str = Field(max_length=500)  # sin query string: puede traer firmas HMAC
    route: str | None = Field(default=None, max_length=200)  # plantilla: /escritos/{escrito_id}
    status_code: int
    duration_ms: int
    ip: str | None = Field(default=None, max_length=45)
    user_agent: str | None = Field(default=None, max_length=300)


class AuditTrail(SQLModel, table=True):
    """Un alta, modificación o baja de un modelo vía ORM. Lo graba `app.audit.trail`."""

    __table_args__ = (Index("ix_audittrail_model_model_id", "model", "model_id"),)

    id: int | None = Field(default=None, primary_key=True)
    # Sin FK a auditentry: la entry se graba recién cuando termina el request.
    request_id: uuid.UUID | None = Field(default=None, index=True)
    created_at: datetime = Field(
        default_factory=utcnow, sa_type=DateTime(timezone=True), index=True
    )
    user_id: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    action: str = Field(max_length=10)  # create | update | delete
    model: str = Field(max_length=50)  # nombre de la tabla
    model_id: str = Field(max_length=64)  # str: hay PKs int y UUID
    # {campo: [viejo, nuevo]}; en create viejo es null, en delete nuevo es null.
    changes: dict = Field(sa_type=JSONB)


class AuditLog(SQLModel, table=True):
    """Acción de negocio ("escrito.finalized"). Se graba con `app.audit.audit()`."""

    __table_args__ = (Index("ix_auditlog_model_model_id", "model", "model_id"),)

    id: int | None = Field(default=None, primary_key=True)
    request_id: uuid.UUID | None = Field(default=None, index=True)
    created_at: datetime = Field(
        default_factory=utcnow, sa_type=DateTime(timezone=True), index=True
    )
    user_id: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    action: str = Field(max_length=100, index=True)  # "<recurso>.<verbo en pasado>"
    model: str | None = Field(default=None, max_length=50)
    model_id: str | None = Field(default=None, max_length=64)
    data: dict | None = Field(default=None, sa_type=JSONB)


class AuditCurl(SQLModel, table=True):
    """Un llamado HTTP del backend a un servicio externo (PUMA, ONLYOFFICE), con su request y
    su respuesta. Es el panel "Curl" de Yii2Audit. Lo arma `app.audit.http.ClienteAuditado` y
    lo graba el middleware junto con el `AuditEntry` del request que lo originó."""

    id: int | None = Field(default=None, primary_key=True)
    # Sin FK a auditentry, como el trail: se graban juntos al terminar el request.
    request_id: uuid.UUID = Field(index=True)
    created_at: datetime = Field(
        default_factory=utcnow, sa_type=DateTime(timezone=True), index=True
    )
    user_id: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    servicio: str = Field(max_length=30, index=True)  # puma | onlyoffice
    method: str = Field(max_length=10)
    url: str = Field(max_length=2000)  # con apikey, token y firma enmascarados
    request_headers: dict = Field(sa_type=JSONB)
    request_body: str | None = Field(default=None, sa_type=Text)
    # NULL: no hubo respuesta (timeout, error de red); ver `error`.
    status_code: int | None = None
    duration_ms: int
    response_headers: dict | None = Field(default=None, sa_type=JSONB)
    # Texto (JSON, HTML...) truncado a AUDIT_LLAMADAS_MAX_BODY; NULL si es binario o no hubo.
    response_body: str | None = Field(default=None, sa_type=Text)
    response_size: int | None = None  # bytes de la respuesta completa
    error: str | None = Field(default=None, max_length=500)


class Tematica(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    descripcion: str = Field(max_length=100, unique=True)


class CriterioActuacion(SQLModel, table=True):
    __tablename__ = "criterio_actuacion"

    id: int | None = Field(default=None, primary_key=True)
    descripcion: str = Field(max_length=100, unique=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))


class ObjetoPronunciamiento(SQLModel, table=True):
    __tablename__ = "objeto_pronunciamiento"

    id: int | None = Field(default=None, primary_key=True)
    descripcion: str = Field(max_length=100, unique=True)
    created_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))


class CarpetaFirma(SQLModel, table=True):
    """Sesión de firma (port de syncfirma `Carpeta`). En Yii vivía en caché; acá en la DB para
    no depender de la memoria del proceso. El firmador externo la opera con un JWT propio."""

    __tablename__ = "carpeta_firma"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    # pendiente | completada | cancelada | expirada (ver app.firma.service.ESTADOS)
    estado: str = Field(default="pendiente", max_length=20)
    created_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    # SHA-256 del único JWT válido para la carpeta; al reemitir el token cambia y el viejo muere.
    token_hash: str | None = Field(default=None, max_length=64)
    token_jti: str | None = Field(default=None, max_length=64)
    token_revocado: bool = Field(default=False)
    # Certificado informado por el firmador (headers X-Certificate-*) al subir los firmados.
    certificado_cn: str | None = Field(default=None, sa_type=Text)
    certificado_serial: str | None = Field(default=None, max_length=200)
    certificado_emisor: str | None = Field(default=None, sa_type=Text)
    certificado_huella: str | None = Field(default=None, max_length=200)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))

    documentos: list["CarpetaFirmaDocumento"] = Relationship(
        back_populates="carpeta", passive_deletes=True
    )


class CarpetaFirmaDocumento(SQLModel, table=True):
    """Un escrito dentro de una carpeta de firma (los `documents` de la Carpeta de Yii)."""

    __tablename__ = "carpeta_firma_documento"
    __table_args__ = (
        UniqueConstraint("carpeta_id", "escrito_id", name="uq_carpeta_firma_documento"),
    )

    id: int | None = Field(default=None, primary_key=True)
    carpeta_id: uuid.UUID = Field(foreign_key="carpeta_firma.id", index=True, ondelete="CASCADE")
    escrito_id: int = Field(foreign_key="escrito.id", index=True, ondelete="CASCADE")
    # pendiente | firmado | error
    estado: str = Field(default="pendiente", max_length=20)
    error: str | None = Field(default=None, sa_type=Text)
    firmado_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))

    carpeta: CarpetaFirma | None = Relationship(back_populates="documentos")
    escrito: Escrito | None = Relationship()


class FirmaEscrito(SQLModel, table=True):
    """Un PDF firmado de un escrito. Cada firma sobre el PDF anterior agrega una fila (firmas
    sucesivas); la de mayor id es la versión vigente. El escrito (fila y .docx) no se toca."""

    __tablename__ = "firma_escrito"

    id: int | None = Field(default=None, primary_key=True)
    escrito_id: int = Field(foreign_key="escrito.id", index=True, ondelete="CASCADE")
    carpeta_id: uuid.UUID | None = Field(
        default=None, foreign_key="carpeta_firma.id", index=True, ondelete="SET NULL"
    )
    user_id: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    archivo: str = Field(max_length=255)  # nombre dentro de la carpeta del escrito
    sha256: str = Field(max_length=64)
    tamanio: int
    certificado_cn: str | None = Field(default=None, sa_type=Text)
    certificado_serial: str | None = Field(default=None, max_length=200)
    certificado_emisor: str | None = Field(default=None, sa_type=Text)
    certificado_huella: str | None = Field(default=None, max_length=200)
    created_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))


class FirmaLimite(SQLModel, table=True):
    """Ventana fija de rate limit del API del firmador (port de `RateLimitIdentity`).
    Se escribe solo con un upsert de Core (ver app.firma.limite)."""

    __tablename__ = "firma_limite"

    clave: str = Field(primary_key=True, max_length=64)
    ventana: datetime = Field(sa_type=DateTime(timezone=True))
    cantidad: int = Field(default=0)


class Dictamen(SQLModel, table=True):
    """Número de dictamen (nro/año) asignado a un escrito finalizado. Uno a uno con Escrito."""

    __table_args__ = (UniqueConstraint("anio", "nro_dictamen", name="uq_dictamen_anio_nro"),)

    id: int | None = Field(default=None, primary_key=True)
    anio: int
    nro_dictamen: int
    id_escrito: int = Field(foreign_key="escrito.id", unique=True, index=True, ondelete="RESTRICT")
    created_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))

    escrito: Escrito | None = Relationship(back_populates="dictamen")


class ExpedienteAdjunto(SQLModel, table=True):
    """Vincula un adjunto a un expediente. Un adjunto es de un solo expediente o movimiento."""

    __tablename__ = "expediente_adjunto"

    id_attachment: int = Field(foreign_key="attachment.id", primary_key=True, ondelete="CASCADE")
    id_expediente: int = Field(foreign_key="expediente.id", index=True, ondelete="CASCADE")


class MovimientoAdjunto(SQLModel, table=True):
    """Vincula un adjunto a un movimiento de expediente."""

    __tablename__ = "movimiento_adjunto"

    id_attachment: int = Field(foreign_key="attachment.id", primary_key=True, ondelete="CASCADE")
    id_movimiento: uuid.UUID = Field(
        foreign_key="movimientoexpediente.id", index=True, ondelete="CASCADE"
    )


class EnvioPuma(SQLModel, table=True):
    """Registro único de todo lo que se envía a PUMA (ingreso simple y los envíos que vengan).

    Una fila por envío, cualquiera sea la operación. Lo común va en columnas (quién, cuándo,
    a qué expediente, cómo terminó) y lo propio de cada operación en JSONB: `datos` es el body
    enviado (sin el contenido de los archivos), `archivos` describe los archivos mandados y
    `respuesta` es lo que contestó PUMA. La fila se graba como `pendiente` antes de llamar, así
    queda rastro aunque el proceso muera a mitad del envío. Lógica en `app.puma.envios`.
    """

    __tablename__ = "envio_puma"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    operacion: str = Field(max_length=50, index=True)  # "ingreso-simple", ...
    estado: str = Field(default="pendiente", max_length=20, index=True)  # pendiente|enviado|error
    user_id: int | None = Field(
        default=None, foreign_key="user.id", index=True, ondelete="SET NULL"
    )
    # Vínculos locales opcionales: SET NULL para que el historial sobreviva al borrado.
    id_expediente: int | None = Field(
        default=None, foreign_key="expediente.id", index=True, ondelete="SET NULL"
    )
    id_movimiento: uuid.UUID | None = Field(
        default=None, foreign_key="movimientoexpediente.id", index=True, ondelete="SET NULL"
    )
    id_escrito: int | None = Field(
        default=None, foreign_key="escrito.id", index=True, ondelete="SET NULL"
    )
    # Copia del expediente de PUMA (queda aunque se borre el expediente local).
    id_expediente_puma: uuid.UUID | None = Field(default=None, index=True)
    # Request de la app que hizo el envío: une con AuditEntry / AuditCurl.
    request_id: uuid.UUID | None = Field(default=None, index=True)
    url: str | None = Field(default=None, max_length=2000)  # apikey enmascarada
    datos: dict = Field(default_factory=dict, sa_type=JSONB)
    archivos: list | None = Field(default=None, sa_type=JSONB)
    respuesta: dict | list | str | None = Field(default=None, sa_type=JSONB)
    status_code: int | None = None  # HTTP de PUMA; NULL si no respondió
    # Id de lo que creó PUMA (en ingreso simple, `data.id_expediente_movimiento`).
    id_puma: str | None = Field(default=None, max_length=100, index=True)
    mensaje: str | None = Field(default=None, sa_type=Text)  # error o mensaje de PUMA
    created_at: datetime = Field(
        default_factory=utcnow, sa_type=DateTime(timezone=True), index=True
    )
    finalizado_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
