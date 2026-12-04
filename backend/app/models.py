"""Modelos de base de datos. 5 tablas: User, Category, Post, Comment, Attachment."""

import uuid
from datetime import datetime, timezone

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
    fecha_creacion: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
