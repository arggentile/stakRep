"""Esquemas Pydantic de request/response (separados de los modelos de DB)."""
"""
Define las estructuras de datos que entran (requests) y salen (responses) de la API, separadas de las tablas 
de la base de datos para validar formatos y evitar exponer datos sensibles (como hashes de contraseñas).
"""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    UUID4,            # Valida específicamente UUID versión 4
    AwareDatetime,    # Exige que la fecha/hora incluya zona horaria (ej. -03:00 o Z)
    BaseModel,        # Clase base de Pydantic para validación y serialización
    EmailStr,         # Valida formato de correo electrónico
    Field,            # Define restricciones (largo mínimo/máximo, mayor que, valores por defecto)
    StringConstraints,# Restricciones reutilizables para cadenas de texto
    model_validator,  # Decorador para validaciones que involucran varios campos a la vez
)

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
    is_admin: bool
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
    # Opcional: al crear desde "Mis expedientes en PUMA" el front ya la tiene.
    caratula: str | None = Field(default=None, max_length=2000)
    numero_expediente: str | None = Field(default=None, max_length=200)
    estado_expediente: str | None = Field(default=None, max_length=200)
    tipo_proceso: str | None = Field(default=None, max_length=500)
    id_persona_asignada: int | None = Field(default=None, gt=0)
    id_secretaria: UUID | None = None


class ExpedienteUpdate(BaseModel):
    """Solo cambia lo enviado. `null` en persona asignada o secretaría las quita."""

    id_expediente_puma: UUID4 | None = None
    id_persona_asignada: int | None = Field(default=None, gt=0)
    id_secretaria: UUID | None = None


class ExpedienteOut(ExpedienteBase):
    id: int
    caratula: str | None
    numero_expediente: str | None
    estado_expediente: str | None
    tipo_proceso: str | None
    id_persona_asignada: int | None
    persona_asignada: AuthorSummary | None
    id_secretaria: UUID | None
    fecha_creacion: datetime
    updated_at: datetime


class ExpedienteSummary(BaseModel):
    id: int
    id_expediente_puma: UUID4


# ---------- MovimientoExpediente ----------
class MovimientoExpedienteBase(BaseModel):
    id_expediente: int = Field(gt=0)
    id_estado: UUID
    descripcion: str = Field(min_length=1, max_length=2000)
    # Fecha del movimiento, elegida por el usuario. Exige zona horaria.
    fecha_creacion: AwareDatetime
    id_escrito: int | None = Field(default=None, gt=0)
    # Copias de los datos del escrito; si se vincula un escrito y faltan, se toman de él.
    tipo_escrito: str | None = Field(default=None, min_length=1, max_length=20)
    asunto: str | None = Field(default=None, min_length=1, max_length=200)
    id_destinatario: int | None = Field(default=None, gt=0)
    # Organismo de PUMA (GET /puma/organismos) y su descripción, tal como vino de PUMA.
    id_secretaria: UUID | None = None
    secretaria: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _secretaria_completa(self) -> Self:
        if (self.id_secretaria is None) != (self.secretaria is None):
            raise ValueError("id_secretaria y secretaria van juntos")
        return self


class MovimientoExpedienteCreate(MovimientoExpedienteBase):
    pass


class MovimientoExpedienteUpdate(BaseModel):
    id_expediente: int | None = Field(default=None, gt=0)
    id_estado: UUID | None = None
    descripcion: str | None = Field(default=None, min_length=1, max_length=2000)
    fecha_creacion: AwareDatetime | None = None
    # null explícito = desvincular el escrito.
    id_escrito: int | None = Field(default=None, gt=0)
    tipo_escrito: str | None = Field(default=None, min_length=1, max_length=20)
    asunto: str | None = Field(default=None, min_length=1, max_length=200)
    id_destinatario: int | None = Field(default=None, gt=0)
    id_secretaria: UUID | None = None
    secretaria: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _sin_null_en_obligatorios(self) -> Self:
        """Solo `id_escrito` admite null; en el resto, null no es un valor válido."""
        for campo in ("id_expediente", "id_estado", "descripcion", "fecha_creacion"):
            if campo in self.model_fields_set and getattr(self, campo) is None:
                raise ValueError(f"{campo} no puede ser null")
        # La secretaría se cambia o se borra entera: id y descripción juntos.
        enviados = {"id_secretaria", "secretaria"} & self.model_fields_set
        if enviados and (
            len(enviados) == 1 or (self.id_secretaria is None) != (self.secretaria is None)
        ):
            raise ValueError("id_secretaria y secretaria van juntos")
        return self


class MovimientoExpedienteOut(MovimientoExpedienteBase):
    id: UUID
    updated_at: datetime


class MovimientoExpedienteSummary(BaseModel):
    id: UUID
    id_expediente: int
    fecha_creacion: datetime


class EstadoMovimientoCreate(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)


class EstadoMovimientoOut(BaseModel):
    id: UUID
    nombre: str


class EscritoVinculadoOut(BaseModel):
    """Resumen del escrito de un movimiento. `asunto` es null si el escrito es de otro usuario."""

    id: int
    referencia: str
    estado: str
    asunto: str | None
    propio: bool


class ExpedienteDeMovimientoOut(BaseModel):
    """Datos del expediente para mostrar en el listado general de movimientos."""

    id: int
    numero_expediente: str | None
    caratula: str | None


class MovimientoExpedienteDetalleOut(MovimientoExpedienteOut):
    estado: EstadoMovimientoOut
    escrito: EscritoVinculadoOut | None
    destinatario: AuthorSummary | None
    expediente: ExpedienteDeMovimientoOut


# ---------- Catálogos (temáticas, criterios de actuación) ----------
DescripcionCatalogo = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class TematicaBase(BaseModel):
    descripcion: DescripcionCatalogo


class TematicaCreate(TematicaBase):
    pass


class TematicaUpdate(BaseModel):
    descripcion: DescripcionCatalogo | None = None


class TematicaOut(TematicaBase):
    id: int


class TematicaSummary(BaseModel):
    id: int
    descripcion: str


class CriterioActuacionBase(BaseModel):
    descripcion: DescripcionCatalogo


class CriterioActuacionCreate(CriterioActuacionBase):
    pass


class CriterioActuacionUpdate(BaseModel):
    descripcion: DescripcionCatalogo | None = None


class CriterioActuacionOut(CriterioActuacionBase):
    id: int
    created_at: datetime
    updated_at: datetime


class CriterioActuacionSummary(BaseModel):
    id: int
    descripcion: str


# ---------- Dictámenes ----------
AnioDictamen = Annotated[int, Field(ge=1900, le=2100)]
NroDictamen = Annotated[int, Field(gt=0)]


class DictamenBase(BaseModel):
    anio: AnioDictamen
    nro_dictamen: NroDictamen


class DictamenCreate(DictamenBase):
    id_escrito: int = Field(gt=0)


class DictamenUpdate(BaseModel):
    anio: AnioDictamen | None = None
    nro_dictamen: NroDictamen | None = None
    id_escrito: int | None = Field(default=None, gt=0)


class DictamenOut(DictamenBase):
    id: int
    id_escrito: int
    created_at: datetime
    updated_at: datetime


class DictamenSummary(BaseModel):
    id: int
    anio: int
    nro_dictamen: int
