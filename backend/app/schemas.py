"""Esquemas Pydantic de request/response (separados de los modelos de DB)."""

from datetime import datetime

from pydantic import UUID4, BaseModel, EmailStr, Field


# ---------- Auth ----------
class UserRegister(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=72)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: EmailStr
    name: str
    created_at: datetime


# ---------- Category ----------
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    slug: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9-]+$")


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str


# ---------- Post ----------
class PostCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1)
    category_id: int


class PostUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, min_length=1)
    category_id: int | None = None


class AuthorSummary(BaseModel):
    id: int
    name: str


class CategorySummary(BaseModel):
    id: int
    name: str
    slug: str


class AttachmentOut(BaseModel):
    id: int
    filename: str
    content_type: str
    size: int
    created_at: datetime


class CommentOut(BaseModel):
    id: int
    body: str
    created_at: datetime
    author: AuthorSummary


class PostListOut(BaseModel):
    id: int
    title: str
    created_at: datetime
    author: AuthorSummary
    category: CategorySummary
    comments_count: int
    attachments_count: int


class PostDetailOut(BaseModel):
    id: int
    title: str
    content: str
    created_at: datetime
    updated_at: datetime
    author: AuthorSummary
    category: CategorySummary
    comments: list[CommentOut]
    attachments: list[AttachmentOut]


# ---------- Comment ----------
class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


# ---------- Expediente ----------
class ExpedienteBase(BaseModel):
    id_expediente_puma: UUID4


class ExpedienteCreate(ExpedienteBase):
    pass


class ExpedienteUpdate(BaseModel):
    id_expediente_puma: UUID4 | None = None


class ExpedienteOut(ExpedienteBase):
    id: int
    fecha_creacion: datetime
    updated_at: datetime


class ExpedienteSummary(BaseModel):
    id: int
    id_expediente_puma: UUID4
