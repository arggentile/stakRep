# Blog API + ONLYOFFICE — Starter FastAPI + Next.js

Starter funcional con:

- **Backend FastAPI** (Python 3.12, SQLModel, Alembic, JWT, uploads)
- **Frontend Next.js 15** (TypeScript, Tailwind, TanStack Query, Zustand, RHF+Zod)
- **PostgreSQL 16**
- **ONLYOFFICE Docs Community** integrado para edición de documentos .docx embebida

## Dominio

Dos features conviven:

**1. Blog** — 5 tablas base: `User`, `Category`, `Post`, `Comment`, `Attachment`
(subida de archivos genérica).

**2. Escritos editables con ONLYOFFICE** — 2 tablas: `Escrito`, `EscritoEvento`.
Un escrito puede ser suelto o estar atado a un post (`post_id` nullable).
Flujo: se crea desde plantilla (`nota`, `informe`, `solicitud`) o desde un
documento existente (.docx/.doc/.rtf convertido por ONLYOFFICE), se edita
embebido en la página, y se finaliza para quedar inmutable y descargable.

## Requisitos

- Docker Desktop (o Docker Engine + Compose v2)
- Alternativamente para dev manual: Python 3.12+ con `uv`, Node 20+ con `pnpm`, PostgreSQL 16

## Arranque rápido

```bash
# 1. Variables de entorno
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local
cp .env.example .env

# 2. Generar secreto para ONLYOFFICE y ponerlo en .env de la raíz
echo "ONLYOFFICE_JWT_SECRET=$(openssl rand -hex 32)" > .env

# 3. Levantar todo
docker compose up --build -d

# 4. ONLYOFFICE tarda ~2:30 min la primera vez. Esperá:
docker compose logs -f onlyoffice   # Ctrl+C cuando veas "Document Server is ready"
curl http://localhost:8081/healthcheck   # debe responder: true
```

URLs:

- Frontend: http://localhost:3000
- Backend / Swagger: http://localhost:8000/docs
- ONLYOFFICE: http://localhost:8081 (solo bienvenida; el editor se usa embebido)
- Postgres: localhost:5432 (dev/dev/blog)

## Primeros pasos

1. Abrí http://localhost:3000/register y creá un usuario.
2. **Posts**: creá un post, agregá comentarios, subí un adjunto (http://localhost:3000).
3. **Escritos**: entrá a http://localhost:3000/escritos → "Redactar escrito",
   elegí un tipo, destinatario y asunto → "Crear y redactar" → se abre el editor
   de ONLYOFFICE con la plantilla ya completada → "Finalizar redacción" → podés
   descargar el .docx.

## Arranque manual (sin Docker)

### Backend

```bash
cd backend
uv sync
# Crea una DB Postgres y Redis localmente, o apunta DATABASE_URL a una existente
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Necesitás **ONLYOFFICE Docs Community** corriendo aparte (imagen oficial
`onlyoffice/documentserver:10.0.0.1`) con el mismo `JWT_SECRET` que el backend.

### Frontend

```bash
cd frontend
pnpm install
pnpm dev
```

## Estructura

```
proyecto/
├── .devcontainer/                    VS Code Dev Containers
├── docker-compose.yml                db + onlyoffice + backend + frontend
├── .env.example                      ONLYOFFICE_JWT_SECRET para la raíz
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── migrations/
│   │   └── versions/
│   │       ├── 001_initial.py        users, categories, posts, comments, attachments
│   │       └── 002_escritos.py       escrito, escritoevento
│   └── app/
│       ├── main.py                   entrypoint + lifespan + CORS
│       ├── config.py                 pydantic-settings
│       ├── db.py                     engine + session
│       ├── auth.py                   JWT + bcrypt
│       ├── models.py                 7 modelos SQLModel
│       ├── schemas.py                Pydantic I/O
│       ├── onlyoffice/               módulo de integración
│       │   ├── client.py             firma JWT, firma URL, comando, converter
│       │   ├── service.py            lifecycle: crear, guardar, callback, finalizar
│       │   └── templates.py          plantillas .docx con marcadores ${...}
│       ├── templates/                nota.docx, informe.docx, solicitud.docx
│       └── routers/
│           ├── auth.py               register, login, me
│           ├── categories.py         CRUD categorías
│           ├── posts.py              CRUD posts + ownership
│           ├── comments.py           CRUD comments
│           ├── attachments.py        upload/download
│           ├── escritos.py           CRUD escritos + editor-config + guardar + descargar
│           └── onlyoffice_webhook.py GET /documento + POST /callback (llamados por ONLYOFFICE)
└── frontend/
    ├── Dockerfile
    ├── package.json                  Next 15.1 + React 19 + TanStack + Tailwind
    └── src/
        ├── app/
        │   ├── layout.tsx            layout + Providers + Nav
        │   ├── page.tsx              home: listado de posts
        │   ├── login/, register/
        │   ├── posts/
        │   │   ├── new/              crear post
        │   │   └── [id]/             detalle + attachments + comments
        │   └── escritos/
        │       ├── page.tsx          listado de escritos
        │       ├── nuevo/            crear (con selector de tipo + upload opcional)
        │       └── [id]/
        │           ├── page.tsx      detalle + log de eventos ONLYOFFICE
        │           └── redactar/     editor embebido (fullscreen)
        ├── components/
        │   ├── nav.tsx
        │   ├── OnlyOfficeEditor.tsx  componente que embebe DocsAPI.DocEditor
        │   └── ui/                   Button, Input, Label, FieldError, Textarea, Select
        ├── lib/
        │   ├── api.ts                cliente HTTP genérico
        │   ├── escritos.ts           endpoints de /escritos
        │   └── utils.ts              cn(), formatDate(), formatBytes()
        └── stores/
            └── auth.ts               Zustand (token)
```

## Seguridad de la integración ONLYOFFICE

- **JWT compartido** (`ONLYOFFICE_JWT_SECRET`) firma la config del editor y
  autentica los callbacks. **Nunca lo commitees** con un valor real.
- **Firma HMAC propia** en URLs de `/onlyoffice/documento` y `/onlyoffice/callback`,
  con clave derivada (`oolab-url-v1`) distinta del JWT.
- **Campo `operation`** en el JWT distingue `download`/`callback`/`command`.
- **Nonce `userdata`** en forcesave para identificar la respuesta del callback.
- **Verificación de magic bytes PK\x03\x04** al recibir el archivo guardado.
- **Escritura atómica** (temp + rename) al almacenar.
- Reescritura de URL para que la descarga del archivo guardado pase por la red
  interna de Docker.

## Endpoints principales

### Blog

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`
- `GET /categories`, `POST /categories`
- `GET /posts`, `POST /posts`, `GET /posts/{id}`, `DELETE /posts/{id}`
- `POST /posts/{id}/comments`
- `POST /posts/{id}/attachments` (multipart), `GET /attachments/{id}/download`

### Escritos

- `GET /escritos/tipos` — nota / informe / solicitud
- `GET /escritos` — listado del usuario (filtro `?post_id=X`)
- `POST /escritos` (multipart: tipo, asunto, destinatario, post_id?, archivo?)
- `GET /escritos/{id}` — detalle
- `GET /escritos/{id}/eventos` — historial ONLYOFFICE
- `GET /escritos/{id}/editor-config` — config firmada para DocEditor
- `POST /escritos/{id}/guardar?finalizar=true|false`
- `GET /escritos/{id}/estado`
- `GET /escritos/{id}/descargar` — .docx finalizado
- `DELETE /escritos/{id}` (solo borrador)
- `GET /onlyoffice/documento` ← llamado por el Document Server
- `POST /onlyoffice/callback` ← llamado por el Document Server

Swagger completo: http://localhost:8000/docs

## Troubleshooting

- **ONLYOFFICE no levanta**: la primera vez tarda 2-3 minutos generando datos. Si
  después de 5 minutos `curl http://localhost:8081/healthcheck` sigue sin
  responder, revisá `docker compose logs onlyoffice`.
- **"JWT inválido" en el callback**: el `ONLYOFFICE_JWT_SECRET` del backend y del
  servicio `onlyoffice` tienen que ser **el mismo**. Compose los toma de la misma
  variable del `.env` de la raíz; verificá que esté seteada.
- **El editor muestra "Error al abrir el documento"**: típicamente es un
  problema de red interna. Verificá que `APP_INTERNAL_URL=http://backend:8000`
  (el nombre del servicio Docker, no `localhost`).
- **Reset total**: `docker compose down -v && docker compose up --build`.

## Observabilidad y audit
- Logs estructurados con structlog (JSON en prod, console en dev).
- Sentry para errores (activado con SENTRY_DSN; vacío = off).
- Slow queries SQL loggeadas via listener en app/observability.py.
- Audit log de acciones de negocio en tabla auditlog + helper app/audit.py.
- Convención de nombres de acción: "<recurso>.<verbo>" en pasado
  (post.created, escrito.finalized, auth.login.failed).
- UI admin para explorar: /admin/audit.