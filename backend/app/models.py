"""Modelos de base de datos. 5 tablas: User, Category, Post, Comment, Attachment."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Index, Text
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

    posts: list["Post"] = Relationship(back_populates="author", cascade_delete=True)
    comments: list["Comment"] = Relationship(back_populates="author", cascade_delete=True)


class Category(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, max_length=80)
    slug: str = Field(unique=True, index=True, max_length=80)

    posts: list["Post"] = Relationship(back_populates="category")


class Post(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    title: str = Field(max_length=200)
    content: str
    author_id: int = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    category_id: int = Field(foreign_key="category.id", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)

    author: User | None = Relationship(back_populates="posts")
    category: Category | None = Relationship(back_populates="posts")
    comments: list["Comment"] = Relationship(back_populates="post", cascade_delete=True)
    attachments: list["Attachment"] = Relationship(back_populates="post", cascade_delete=True)


class Comment(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    body: str
    post_id: int = Field(foreign_key="post.id", index=True, ondelete="CASCADE")
    author_id: int = Field(foreign_key="user.id", ondelete="CASCADE")
    created_at: datetime = Field(default_factory=utcnow)

    post: Post | None = Relationship(back_populates="comments")
    author: User | None = Relationship(back_populates="comments")


class Attachment(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    post_id: int = Field(foreign_key="post.id", index=True, ondelete="CASCADE")
    filename: str = Field(max_length=255)  # nombre original
    stored_name: str = Field(unique=True, max_length=255)  # nombre en disco
    content_type: str = Field(max_length=100)
    size: int  # bytes
    created_at: datetime = Field(default_factory=utcnow)

    post: Post | None = Relationship(back_populates="attachments")


class Escrito(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True, ondelete="CASCADE")
    # Si está asociado a un post, se enlaza; si no, es un escrito suelto.
    post_id: int | None = Field(
        default=None, foreign_key="post.id", index=True, ondelete="SET NULL"
    )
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
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))

    expediente: Expediente | None = Relationship(back_populates="movimientos")
    estado: EstadoMovimiento | None = Relationship(back_populates="movimientos")
    escrito: Escrito | None = Relationship(back_populates="movimiento")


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
