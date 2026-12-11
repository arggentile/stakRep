---
description: Scaffolding completo de una entidad: modelo + migración + schemas + router + tests. Sigue los patrones del proyecto.
Ejemplos de invocacion:
/scaffold-entity Tag con name (único, max 50), slug (único, patrón [a-z0-9-], max 50), color (string hex opcional, max 7) y relación many-to-many con Post.
/scaffold-entity Supplier con name (max 200), tax_id (único, max 20), email (EmailStr), phone (opcional max 30), active (bool default true), notes (text opcional). Ownership: admin only (require_admin en POST, PATCH, DELETE).
/scaffold-entity Project con name (max 200), description (text), owner_id (FK user, CASCADE), status (enum "active"|"archived" default "active"), budget (float opcional). Timestamps: sí. Ownership: solo el owner.

---

Voy a crear una entidad nueva. Antes de tocar nada, seguí este flujo con pausas de confirmación.

## Fase 0 — Confirmación

Leé los argumentos que te paso y devolvéme:

1. **Nombre de la entidad** (singular, PascalCase para la clase; snake_case para la tabla).
2. **Campos**, cada uno con: nombre, tipo Python, nullable sí/no, default si tiene, unique sí/no, index sí/no, max_length si es string.
3. **Foreign keys**, cada una con: nombre, apunta a (tabla.columna), ondelete (CASCADE / SET NULL / RESTRICT).
4. **Relaciones** (Relationship con back_populates).
5. **Timestamps**: por default created_at + updated_at (TZ-aware). Decime si no van.
6. **Ownership**: ¿quién puede modificar/borrar? Por default, solo el usuario que lo creó. Decime si es distinto (ej. admin only, público).
7. **Endpoints a generar**: por default GET lista, POST, GET detalle, PATCH, DELETE. Decime si se saltea alguno.

Esperá mi OK (o correcciones) antes de seguir.

## Fase 1 — Modelo + migración

Una vez aprobado:

1. **Modelo** en `app/models.py`, al final del archivo:
   - Hereda de `SQLModel, table=True`.
   - PK `id: int | None = Field(default=None, primary_key=True)`.
   - Campos con `Field()` detallando constraints.
   - FKs con `foreign_key="tabla.id"`, `index=True`, `ondelete="..."`.
   - Timestamps con `default_factory=utcnow` (importar de app.models si ya existe el helper).
   - `Relationship(back_populates=...)` en ambos lados de la relación.
   - Si hace falta, actualizar los modelos relacionados con el back_populates.

2. **Migración** autogenerada:
   - Correr `uv run alembic revision --autogenerate -m "agregar <entidad>"` dentro del contenedor.
   - **Mostrame el archivo generado completo** antes de aplicar.
   - Verificar: tipos correctos, FKs con ondelete, índices esperados, server_default si corresponde.
   - Esperá mi OK.
   - Aplicar con `uv run alembic upgrade head`.

## Fase 2 — Schemas

En `app/schemas.py`, al final:

- `<Nombre>Base(BaseModel)` con los campos comunes (sin id, sin timestamps).
- `<Nombre>Create(<Nombre>Base)` para el POST (puede agregar campos como password, FKs opcionales, etc).
- `<Nombre>Update(BaseModel)` con todos los campos opcionales (para PATCH).
- `<Nombre>Out(<Nombre>Base)` con id + timestamps para devolver.
- `<Nombre>Summary(BaseModel)` con id + campos mínimos (para incluir en responses de otras entidades).

Usá EmailStr, Field con constraints (min_length, max_length, pattern, gt, lt), tipos Pydantic apropiados.

## Fase 3 — Router

En `app/routers/<nombre>.py` (plural):

- `APIRouter(prefix="/<plural>", tags=["<plural>"])`.
- Imports: `Depends`, `HTTPException`, `status`, `Session`, `select`, el modelo, los schemas, `get_current_user`, `get_session`, `audit` si existe en el proyecto.
- Helper `_buscar_propio(session, id, user)` que haga `session.get` y chequee ownership (si aplica).
- Endpoints en este orden:
  - `GET ""` → listado con paginación (`limit`, `offset`) y filtros opcionales. `response_model=list[<Nombre>Out]`.
  - `POST ""` → crear. Status 201. Depends de `get_current_user`.
  - `GET "/{id}"` → detalle. Usar selectinload para relaciones para evitar N+1.
  - `PATCH "/{id}"` → actualizar. `data.model_dump(exclude_unset=True)`. Chequeo de ownership. Update `updated_at`.
  - `DELETE "/{id}"` → borrar. Status 204. Chequeo de ownership.
- Llamar `audit()` después de cada operación de escritura (si existe el helper en el proyecto). Convención: `<entidad>.created`, `<entidad>.updated`, `<entidad>.deleted`.

## Fase 4 — Registrar router

En `app/main.py`:

- Import: `from app.routers import <nombre>`.
- `app.include_router(<nombre>.router)` en el bloque de routers.

## Fase 5 — Tests

En `tests/test_<nombre>.py`:

- Fixture `auth_headers` si no existe en `conftest.py` (crear user, login, devolver headers).
- Tests:
  - `test_listar_<entidad>` (GET "", esperar 200).
  - `test_crear_<entidad>_sin_auth` → 401.
  - `test_crear_<entidad>_ok` → 201, verificar que el ID viene y los campos coinciden.
  - `test_crear_<entidad>_validacion_fallida` → 422 con campo inválido.
  - `test_obtener_<entidad>_inexistente` → 404.
  - `test_borrar_<entidad>_de_otro_usuario` → 403 (si aplica ownership).
  - `test_borrar_<entidad>_propio_ok` → 204.
  - Al menos un test por constraint relevante (unique, FK, etc).

## Fase 6 — Verificación final

1. `make test` → mostrame el output completo.
2. `make lint` → corregí los warnings.
3. `make fmt` → aplicar formato.
4. `git status` → mostramelo.
5. Proponé mensaje de commit convencional: `feat(<entidad>): agregar CRUD de <nombre>`.

NO commitees sin que te lo apruebe.

## Reglas transversales

- Seguir patrones existentes del proyecto (mirar `routers/criterios_actuacion.py` como referencia).
- Type hints en todo.
- Docstrings cortos solo donde la intención no es obvia.
- NO agregar features no pedidas (si yo no pido soft-delete, no lo pongas).
- NO modificar entidades existentes salvo el back_populates de la relación.
- Si algo no cabe en el patrón, preguntame en vez de inventar.

Entidad a crear: $ARGUMENTS
