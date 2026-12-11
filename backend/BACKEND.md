# Cómo funciona el backend — guía para recién llegados

Este documento explica **todo el backend**: qué tecnologías usa, qué hace cada archivo, cómo se
conectan entre sí y cómo viaja un pedido desde que llega hasta que responde. Está pensado para
alguien que **recién empieza** con Python web, FastAPI, bases de datos y Docker: cada concepto se
explica la primera vez que aparece.

> Si algo de acá contradice al código, manda el código. Si contradice a `CLAUDE.md`, también
> conviene revisar el código: es lo más reciente.

---

## Índice

1. [La foto general](#1-la-foto-general)
2. [Las tecnologías, una por una](#2-las-tecnologías-una-por-una)
3. [Conceptos que vas a ver todo el tiempo](#3-conceptos-que-vas-a-ver-todo-el-tiempo)
4. [Mapa de carpetas y archivos](#4-mapa-de-carpetas-y-archivos)
5. [El recorrido de un pedido (request) de punta a punta](#5-el-recorrido-de-un-pedido-request-de-punta-a-punta)
6. [Archivo por archivo: el núcleo](#6-archivo-por-archivo-el-núcleo)
7. [La base de datos: modelos y migraciones](#7-la-base-de-datos-modelos-y-migraciones)
8. [Los routers (endpoints)](#8-los-routers-endpoints)
9. [Módulo ONLYOFFICE y escritos](#9-módulo-onlyoffice-y-escritos)
10. [Módulo PUMA](#10-módulo-puma)
11. [Módulo de movimientos de expediente](#11-módulo-de-movimientos-de-expediente)
12. [Módulo de firma digital](#12-módulo-de-firma-digital)
13. [Módulo de auditoría](#13-módulo-de-auditoría)
14. [Seguridad: los cuatro tipos de autenticación](#14-seguridad-los-cuatro-tipos-de-autenticación)
15. [Tests](#15-tests)
16. [Cómo se levanta todo (Docker y make)](#16-cómo-se-levanta-todo-docker-y-make)
17. [Diagrama de dependencias entre archivos](#17-diagrama-de-dependencias-entre-archivos)
18. [Glosario rápido](#18-glosario-rápido)

---

## 1. La foto general

El sistema tiene cuatro piezas que corren cada una en su contenedor Docker:

```
                ┌─────────────────────┐
   Navegador ──▶│  frontend (Next.js) │  puerto 3000 — pantallas, formularios
       │        └──────────┬──────────┘
       │                   │ fetch JSON con token JWT
       │                   ▼
       │        ┌─────────────────────┐        ┌──────────────────┐
       │        │  backend (FastAPI)  │───────▶│ db (Postgres 16) │
       │        │  puerto 8000        │◀───────│ puerto 5432      │
       │        └──────┬────────▲─────┘        └──────────────────┘
       │               │        │
       │   comandos,   │        │ descarga del .docx
       │   conversión  ▼        │ y callbacks de guardado
       │        ┌─────────────────────┐
       └───────▶│ onlyoffice (editor) │  puerto 8081 — editor de Word en el navegador
     api.js     └─────────────────────┘

   Además el backend habla con servicios externos por internet:
     • PUMA (sistema judicial): expedientes, movimientos, organismos.
     • El firmador de escritorio (PJRN Firma Digital) habla con el backend para firmar PDFs.
```

El backend es **una API REST**: no genera HTML, solo recibe pedidos HTTP y responde JSON (o
archivos). El frontend es quien dibuja las pantallas.

Conviven varios "dominios" (áreas de negocio):

| Dominio | Qué es | Idioma del código |
|---|---|---|
| **Blog** | Usuarios, categorías, posts, comentarios, adjuntos. Es el "starter" original. | inglés |
| **Escritos** | Documentos `.docx` creados desde plantilla, editados en ONLYOFFICE y finalizados. | español |
| **Expedientes** | Expedientes judiciales locales vinculados a PUMA, con sus movimientos. | español |
| **Catálogos** | Estados de movimiento, temáticas, criterios de actuación (los administra un admin). | español |
| **Firma** | Firma digital de los PDF de escritos finalizados con un firmador externo. | español |
| **Auditoría** | Registro de quién hizo qué, qué cambió en la DB y qué se le pidió a servicios externos. | español |

---

## 2. Las tecnologías, una por una

Las dependencias están en `backend/pyproject.toml`.

| Tecnología | Para qué sirve | Analogía |
|---|---|---|
| **Python 3.12** | El lenguaje. | — |
| **FastAPI** | Framework web: define endpoints (`@router.get("/posts")`), valida datos de entrada y genera documentación automática en `/docs`. | El "recepcionista" que recibe cada pedido y lo manda a la función correcta. |
| **Uvicorn** | Servidor ASGI: el programa que escucha el puerto 8000 y le pasa los pedidos a FastAPI. | El edificio donde trabaja el recepcionista. |
| **Pydantic** | Valida y convierte datos: si un endpoint espera `email: EmailStr`, Pydantic rechaza lo que no sea un email. | El control de documentos en la puerta. |
| **pydantic-settings** | Lee la configuración desde variables de entorno / `.env`. | — |
| **SQLModel** | ORM: te deja trabajar con la DB usando clases Python (`User`, `Post`) en vez de escribir SQL a mano. Está construido sobre **SQLAlchemy** + Pydantic. | Un traductor Python ⇄ SQL. |
| **SQLAlchemy** | El ORM "de verdad" debajo de SQLModel. Algunas partes del código lo usan directo (eventos, `insert`, `selectinload`). | — |
| **psycopg 3** | Driver: la librería que efectivamente se conecta a Postgres por la red. | El cable. |
| **PostgreSQL 16** | La base de datos relacional. Usa tipos especiales como `JSONB` y `UUID`. | — |
| **Alembic** | Migraciones: scripts versionados que crean/modifican tablas (`migrations/versions/*.py`). | El "historial de obras" de la DB. |
| **python-jose** | Crea y verifica **JWT** (tokens firmados). Se usa para login, para ONLYOFFICE y para el firmador. | — |
| **passlib + bcrypt** | Hashea contraseñas (nunca se guardan en texto plano). | — |
| **python-multipart** | Permite recibir formularios y archivos subidos (`UploadFile`, `Form`). | — |
| **httpx** | Cliente HTTP asíncrono para llamar a otros servicios (PUMA, ONLYOFFICE). | El teléfono del backend hacia afuera. |
| **docxtpl / python-docx** | Rellenan plantillas `.docx` con datos (organismo, fecha, asunto…). | — |
| **ONLYOFFICE Docs 10** | Servidor aparte que ofrece un editor de Word en el navegador y convierte formatos (docx→pdf). | — |
| **uv** | Gestor de paquetes/entornos de Python (reemplaza a pip + venv). `uv run ...` corre un comando con las dependencias instaladas. | — |
| **pytest** | Framework de tests. | — |
| **ruff** | Linter y formateador (revisa estilo y errores comunes). | — |
| **Docker / docker compose** | Empaqueta cada servicio en un contenedor y los conecta en una red privada. | — |

---

## 3. Conceptos que vas a ver todo el tiempo

### 3.1 Endpoint y router
Un **endpoint** es una combinación de método HTTP + ruta, por ejemplo `GET /posts/5`. En FastAPI
se escribe así:

```python
router = APIRouter(prefix="/posts")

@router.get("/{post_id}")
def get_post(post_id: int):
    ...
```

Un **router** (`APIRouter`) agrupa endpoints de un mismo recurso. Cada archivo de
`app/routers/` tiene un router, y `main.py` los "enchufa" todos a la app.

### 3.2 Inyección de dependencias (`Depends`)
Es **la idea más importante de FastAPI**. En vez de que cada endpoint abra la DB, verifique el
token, etc., declarás lo que necesitás como parámetro y FastAPI te lo da:

```python
def crear(
    session: Session = Depends(get_session),      # FastAPI abre una sesión de DB
    user: User = Depends(get_current_user),        # FastAPI valida el token y busca el usuario
    client: OnlyOfficeClient = Depends(get_client) # FastAPI te da el cliente de ONLYOFFICE
):
```

Si `get_current_user` falla (no hay token), lanza un 401 y **tu función ni se ejecuta**. Las
dependencias pueden depender de otras: `get_current_admin` depende de `get_current_user`, que
depende de `get_session`.

### 3.3 Sesión de base de datos
Una `Session` es "una conversación con la DB". Patrón típico:

```python
obj = session.get(Escrito, 5)        # SELECT ... WHERE id = 5
obj.asunto = "nuevo"
session.add(obj)                     # marcar para guardar
session.commit()                     # UPDATE ... y confirmar la transacción
session.refresh(obj)                 # releer de la DB (p. ej. para tener el id generado)
```

En este proyecto la sesión es **sincrónica** aunque los endpoints sean `async` (ver 3.4).

### 3.4 `async` / `await`
Una función `async def` puede "pausarse" con `await` mientras espera algo lento (una respuesta
de PUMA, un `sleep`) y dejar que el servidor atienda otros pedidos en el mientras tanto. Se usa
sobre todo donde hay llamadas HTTP a servicios externos. Las funciones `def` normales FastAPI
las corre en un *threadpool* (hilos aparte) para no bloquear.

### 3.5 JWT (JSON Web Token)
Un texto tipo `xxxxx.yyyyy.zzzzz` que contiene datos (ej. `{"sub": "12", "exp": ...}`) y una
**firma** hecha con un secreto. Quien tiene el secreto puede verificar que nadie lo alteró. Acá
se usan **tres** familias de JWT distintas, cada una con su secreto (ver sección 14).

### 3.6 Migración
Un archivo Python que dice "pasar la DB de la versión N a la N+1" (crear tabla, agregar
columna…) y cómo deshacerlo. Alembic lleva la cuenta de cuál fue la última aplicada.

### 3.7 Singleton
Un objeto del que existe **una sola instancia** para toda la app. Los clientes de ONLYOFFICE y
PUMA son singletons: se crean al arrancar y se reutilizan (así reaprovechan las conexiones TCP).

### 3.8 Middleware
Código que envuelve **todos** los pedidos: corre antes y después de cada endpoint. Acá hay dos:
CORS y auditoría.

### 3.9 CORS
El navegador, por seguridad, no deja que una página de `localhost:3000` llame a una API en
`localhost:8000` salvo que la API lo autorice con headers especiales. El `CORSMiddleware` los
agrega.

---

## 4. Mapa de carpetas y archivos

```
backend/
├── Dockerfile               Cómo se arma la imagen del contenedor (Python 3.12 + uv)
├── pyproject.toml           Dependencias y configuración de ruff/pytest
├── uv.lock                  Versiones exactas de cada dependencia (no se edita a mano)
├── alembic.ini              Configuración de Alembic
├── .env / .env.example      Variables de entorno (secretos). .env NO se commitea
├── secrets/                 Clave privada RSA del firmador (gitignored, nunca commitear)
├── uploads/                 Adjuntos de posts (en Docker es un volumen)
│
├── migrations/
│   ├── env.py               Conecta Alembic con los modelos y el DATABASE_URL
│   └── versions/001..017    Una migración por cambio de esquema, en orden
│
├── app/
│   ├── main.py              ★ Punto de entrada: crea la app, middlewares, routers, lifespan
│   ├── config.py            ★ Settings: todas las variables de entorno con sus defaults
│   ├── db.py                ★ Engine de la DB y la dependencia get_session
│   ├── models.py            ★ Todas las tablas (clases SQLModel)
│   ├── schemas.py           Formas de entrada/salida (Pydantic) del blog
│   ├── auth.py              ★ Hash de contraseñas, creación/verificación de JWT, usuario actual
│   ├── cli.py               Comando de consola: hacer admin a un usuario
│   │
│   ├── routers/             Endpoints HTTP, uno por recurso
│   │   ├── auth.py                    /auth (registro, login, me)
│   │   ├── categories.py              /categories
│   │   ├── posts.py                   /posts
│   │   ├── comments.py                /posts/{id}/comments
│   │   ├── attachments.py             /posts/{id}/attachments, /attachments/{id}
│   │   ├── escritos.py                /escritos
│   │   ├── onlyoffice_webhook.py      /onlyoffice (lo llama ONLYOFFICE, no el navegador)
│   │   ├── expedientes.py             /expedientes
│   │   ├── movimientos_expediente.py  /movimientos-expediente
│   │   ├── estados_movimiento.py      /estados-movimiento
│   │   ├── tematicas.py               /tematicas
│   │   ├── criterios_actuacion.py     /criterios-actuacion
│   │   ├── usuarios.py                /usuarios
│   │   ├── puma.py                    /puma (proxy hacia PUMA)
│   │   ├── auditoria.py               /auditoria (solo admin)
│   │   ├── firma.py                   /firma (pantalla web de firma)
│   │   └── sync_firma.py              /sync-firma (lo llama el firmador de escritorio)
│   │
│   ├── onlyoffice/          Integración con el editor
│   │   ├── client.py        Todo lo que habla con ONLYOFFICE (JWT, URLs firmadas, HTTP)
│   │   ├── service.py       Ciclo de vida del escrito (crear, guardar, finalizar, callbacks)
│   │   └── templates.py     Relleno de plantillas .docx
│   ├── templates/           nota.docx, informe.docx, solicitud.docx
│   │
│   ├── puma/                Integración con PUMA
│   │   ├── client.py        Cliente HTTP a la API de PUMA + errores tipados
│   │   └── http.py          Helpers para usar el cliente desde endpoints
│   │
│   ├── movimientos/
│   │   └── service.py       Lógica de movimientos de expediente
│   │
│   ├── firma/               Firma digital de PDF
│   │   ├── tokens.py        JWT del firmador (HS256 o RS256) y archivo .cp-sign
│   │   ├── limite.py        Rate limit por IP del API del firmador
│   │   └── service.py       Carpetas de firma, generación de PDF, guardado de firmados
│   │
│   └── audit/               Auditoría
│       ├── __init__.py      Función audit(): acciones de negocio con nombre
│       ├── contexto.py      Contexto por request (request_id, usuario, llamadas externas)
│       ├── middleware.py    Graba un AuditEntry por request
│       ├── trail.py         Graba los cambios de cada fila (valor viejo → nuevo)
│       └── http.py          ClienteAuditado: httpx que registra cada llamada externa
│
└── tests/                   pytest
    ├── conftest.py          Fixtures compartidas
    ├── limpieza.py          Borra lo que crearon los tests al terminar
    ├── puma_utils.py        PUMA falso para tests
    └── test_*.py            Un archivo de tests por área
```

Los marcados con ★ son los que conviene leer primero.

---

## 5. El recorrido de un pedido (request) de punta a punta

Ejemplo: el frontend pide `GET /escritos/7` con el header `Authorization: Bearer <token>`.

```
1. Uvicorn recibe la conexión en el puerto 8000 y se la pasa a la app FastAPI.

2. CORSMiddleware (capa externa)
   Agrega los headers CORS. Si es un "preflight" OPTIONS del navegador, responde ahí mismo.

3. AuditMiddleware (capa interna)  — app/audit/middleware.py
   Crea un ContextoAudit con un request_id nuevo y lo guarda en una ContextVar
   (una "variable global por request").

4. FastAPI busca qué endpoint corresponde: escritos.router → obtener(id=7).

5. Resuelve las dependencias del endpoint:
   a. get_session()        → abre una Session de DB          (app/db.py)
   b. get_current_user()   → lee el token, lo verifica con JWT_SECRET,
                             busca el User en la DB y anota su id en el contexto de auditoría
                                                              (app/auth.py)

6. Ejecuta el endpoint: _buscar_propio(session, 7, user)
   Si el escrito no existe o es de otro usuario → HTTPException 404 "No existe el escrito."

7. FastAPI convierte el objeto Escrito en JSON usando response_model=EscritoDetailOut
   (filtra solo los campos declarados).

8. Al salir: se cierra la Session (vuelve la conexión al pool).

9. AuditMiddleware: como es un GET y no llamó a servicios externos, NO graba nada.
   (Si hubiera sido POST/PUT/PATCH/DELETE, o hubiera consultado PUMA, grabaría un AuditEntry
   y sus AuditCurl en un hilo aparte.)

10. La respuesta vuelve al navegador.
```

Además, **cada vez que se hace `commit`** en cualquier sesión, el listener de `audit/trail.py`
graba en la tabla `audittrail` qué campos cambiaron.

---

## 6. Archivo por archivo: el núcleo

### `app/main.py` — el punto de entrada
Es lo que arranca Uvicorn (`uvicorn app.main:app`). Hace cuatro cosas:

1. **`lifespan`**: código que corre una vez al arrancar y una vez al apagar.
   - Al arrancar: crea los singletons `OnlyOfficeClient` (`init_client()`) y `PumaClient`
     (`init_puma_client()`) y crea las carpetas `UPLOAD_DIR` y `ESCRITOS_DIR`.
   - Al apagar: cierra los clientes HTTP.
2. **`activar_trail()`**: engancha el listener de auditoría de cambios a SQLAlchemy.
3. **Middlewares**: `AuditMiddleware` y `CORSMiddleware`. El orden importa: el último agregado
   es el primero que ve el pedido. CORS va por fuera para que los OPTIONS no ensucien la
   auditoría. `expose_headers` deja que el JavaScript lea `Content-Disposition` (nombre del
   archivo descargado) y `X-Puma-Url`.
4. **Routers**: `app.include_router(...)` de cada archivo de `routers/`.

También define `GET /` que responde `{"status": "ok"}` (para chequear que está vivo).

### `app/config.py` — configuración
Una clase `Settings(BaseSettings)` con **todas** las variables configurables y sus valores por
defecto. `pydantic-settings` las completa leyendo, en orden: variables de entorno del
contenedor (las define `docker-compose.yml`) y el archivo `.env`. Al final hay
`settings = Settings()`, que se importa desde todos lados (`from app.config import settings`).

Grupos de variables:
- **Base**: `DATABASE_URL`, `JWT_SECRET`, `JWT_EXPIRE_HOURS`, `UPLOAD_DIR`, `MAX_UPLOAD_MB`, `CORS_ORIGINS`.
- **ONLYOFFICE**: `ONLYOFFICE_PUBLIC_URL`, `ONLYOFFICE_INTERNAL_URL`, `APP_INTERNAL_URL`,
  `ONLYOFFICE_JWT_SECRET` (≥32 caracteres), `APP_ORGANISMO`, `ESCRITOS_DIR`.
- **PUMA**: `PUMA_BASE_URL`, `PUMA_API_KEY`, `PUMA_RUN_MODE`, `PUMA_ORGANISMOS_URL`,
  `PUMA_TIMEOUT`, `PUMA_CA_BUNDLE`. Si están vacías, `/puma/*` responde 503.
- **Firma**: `FIRMA_*` (secretos, vencimientos, rate limit, clave RSA, etc.).
- **Auditoría**: `AUDIT_REQUESTS`, `AUDIT_METODOS`, `AUDIT_CAMBIOS`, `AUDIT_LLAMADAS`,
  `AUDIT_LLAMADAS_MAX_BODY`.

### `app/db.py` — conexión a la base
- `engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)`: el "motor" que maneja un
  **pool** (grupo reutilizable) de conexiones a Postgres. `pool_pre_ping` verifica que una
  conexión siga viva antes de usarla.
- `get_session()`: dependencia que abre una `Session` por request y la cierra al terminar
  (`with ... yield`). Es la que ves en casi todos los endpoints.

### `app/auth.py` — autenticación de usuarios
- `hash_password` / `verify_password`: bcrypt vía passlib.
- `create_access_token(user_id)`: arma un JWT HS256 `{"sub": "<id>", "exp": ...}` firmado con
  `JWT_SECRET`, válido `JWT_EXPIRE_HOURS` horas.
- `oauth2_scheme`: le dice a FastAPI que busque `Authorization: Bearer <token>`.
- `get_current_user`: dependencia que decodifica el token, busca el `User` y lo devuelve; si
  algo falla → 401 "No autenticado". Además llama a `registrar_usuario()` para que la auditoría
  sepa quién hizo el pedido.
- `get_current_admin`: igual pero exige `user.is_admin` → si no, 403.

### `app/schemas.py` — formas de entrada/salida del blog
Clases Pydantic que **no son tablas**: describen qué JSON acepta y devuelve cada endpoint del
blog (`UserRegister`, `Token`, `UserOut`, `PostCreate`, `PostDetailOut`, `CommentOut`,
`AttachmentOut`…). Separar modelos (tablas) de schemas (API) evita, por ejemplo, devolver el
`password_hash`. Los schemas de los dominios en español están definidos dentro de cada router.

### `app/cli.py` — comando de administración
`python -m app.cli admin <email>` marca a un usuario como admin. Se usa con
`make admin email=...`. Abre su propia `Session(engine)` porque no corre dentro de un request.

---

## 7. La base de datos: modelos y migraciones

### 7.1 `app/models.py`
Cada clase con `table=True` es una tabla. Los `Field(...)` son columnas y los
`Relationship(...)` son "atajos" para navegar entre tablas relacionadas (ej. `post.author`).

Detalle importante: `utcnow()` devuelve la hora actual **con zona horaria**. Todas las fechas
del proyecto son TZ-aware.

#### Tablas del blog
| Tabla | Campos clave | Relaciones |
|---|---|---|
| `user` | email (único), name, password_hash, `id_persona_puma` (UUID de PUMA), `is_admin` | tiene posts y comments |
| `category` | name, slug (únicos) | tiene posts |
| `post` | title, content, author_id → user, category_id → category | comments, attachments |
| `comment` | body, post_id, author_id | |
| `attachment` | filename (original), stored_name (en disco), content_type, size | pertenece a un post |

#### Tablas de escritos
| Tabla | Para qué |
|---|---|
| `escrito` | Un documento. `estado` = `"borrador"` / `"finalizado"`. `doc_key` = clave de sesión en ONLYOFFICE. `version` cuenta los guardados. `sesion_activa` y `finalizar_pendiente` son **int 0/1** (herencia del sistema PHP original). `guardado_nonce` / `guardado_nonce_ok` coordinan el guardado (ver 9.3). |
| `escritoevento` | El "log" de un escrito: cada cosa que pasó (creado, guardado, callback de ONLYOFFICE…). `origen` = `onlyoffice` / `orden` / `app`. Es lo que muestra la UI en el detalle. |

El archivo físico **no** está en la DB: vive en `ESCRITOS_DIR/{id}/escrito.docx`.

#### Tablas de expedientes
| Tabla | Para qué |
|---|---|
| `expediente` | Expediente local vinculado a uno de PUMA (`id_expediente_puma`, único). Guarda copias de datos de PUMA (carátula, número, estado, tipo de proceso) para buscar rápido sin consultar PUMA. `id_persona_asignada` → user. |
| `estadomovimiento` | Catálogo de estados (PK UUID). Solo los crea un admin. |
| `movimientoexpediente` | Una actuación del expediente: fecha, descripción, estado, secretaría (`id_secretaria` + copia del nombre), y opcionalmente **un** escrito (`id_escrito` UNIQUE). Copia `tipo_escrito` y `asunto` del escrito; `id_destinatario` → user. |
| `tematica`, `criterio_actuacion` | Catálogos simples (descripción única). |

Reglas de borrado (`ondelete`):
- Borrar un expediente borra sus movimientos (`CASCADE`).
- No se puede borrar un escrito que está en un movimiento (`RESTRICT`).
- No se puede borrar un estado en uso (`RESTRICT`).

#### Tablas de firma
| Tabla | Para qué |
|---|---|
| `carpeta_firma` | Una "sesión de firma" (PK UUID): estado (`pendiente`/`completada`/`cancelada`/`expirada`), vencimiento, **hash** del único token válido, datos del certificado del firmante. |
| `carpeta_firma_documento` | Qué escritos hay en cada carpeta y su estado (`pendiente`/`firmado`/`error`). |
| `firma_escrito` | Cada PDF firmado de un escrito. Varias firmas sucesivas = varias filas; la de mayor id es la vigente. |
| `firma_limite` | Contadores del rate limit por IP. |

#### Tablas de auditoría
| Tabla | Qué registra |
|---|---|
| `auditentry` | Un request que escribió (o que llamó a un servicio externo): método, ruta, status, duración, usuario, IP. |
| `audittrail` | Cada alta/modificación/baja de una fila vía ORM: `{campo: [viejo, nuevo]}` en JSONB. |
| `auditlog` | Acciones de negocio con nombre (`firma.carpeta.created`…). |
| `auditcurl` | Cada llamada HTTP a PUMA u ONLYOFFICE, con request y respuesta (credenciales enmascaradas). |

### 7.2 Migraciones (`migrations/`)
- `env.py` importa `settings` y `app.models` para que Alembic conozca el `DATABASE_URL` y las
  tablas.
- `versions/001_initial.py` … `017_firma.py`: cada uno tiene `upgrade()` y `downgrade()`. El
  número indica el orden. Los nombres dicen qué agregan (ej. `006_movimiento_expediente`,
  `009_audit_curl`).
- Al levantar el contenedor se corre `alembic upgrade head` (aplica todas las pendientes).

> ⚠️ `make migration m="..."` usa *autogenerate*: Alembic compara modelos vs DB y propone
> cambios. **Siempre revisá el archivo generado**: suele proponer borrar `UNIQUE` y
> restricciones que sí queremos (ver `CLAUDE.md`).

---

## 8. Los routers (endpoints)

Podés ver y probar todos en **http://localhost:8000/docs** (Swagger, generado por FastAPI).

Leyenda de acceso: 🔓 público · 👤 usuario logueado · 👑 admin · 🤖 lo llama una máquina
(ONLYOFFICE o el firmador) con su propia autenticación.

### Blog
| Archivo | Endpoints | Notas |
|---|---|---|
| `auth.py` | 🔓 `POST /auth/register`, 🔓 `POST /auth/login`, 🔓 `POST /auth/token`, 👤 `GET /auth/me` | register y login devuelven `{access_token}`. `/auth/token` es el mismo login pero con formulario OAuth2 (`username`=email, `password`): lo usa el botón *Authorize* de Swagger; está oculto en `/docs`. |
| `categories.py` | 🔓 `GET /categories`, 👤 `POST /categories` | |
| `posts.py` | 🔓 `GET /posts`, 🔓 `GET /posts/{id}`, 👤 `POST`, `PATCH`, `DELETE` | Solo el autor edita/borra: si no, **403** "No sos el autor". |
| `comments.py` | 👤 `POST /posts/{id}/comments`, `DELETE .../{comment_id}` | |
| `attachments.py` | 👤 `POST /posts/{id}/attachments`, `GET /attachments/{id}/download`, `DELETE /attachments/{id}` | Valida tipo y tamaño (`MAX_UPLOAD_MB`). Guarda con nombre aleatorio en `UPLOAD_DIR` (evita colisiones y *path traversal*). |

### Escritos
| Archivo | Endpoints |
|---|---|
| `escritos.py` | 👤 `GET /escritos/tipos` (plantillas disponibles), `GET /escritos`, `POST /escritos` (multipart: tipo, asunto, destinatario, archivo opcional), `GET /escritos/{id}`, `GET /{id}/eventos`, `GET /{id}/editor-config`, `POST /{id}/guardar` (form `finalizar`), `GET /{id}/estado`, `GET /{id}/descargar` (solo finalizados), `DELETE /{id}` (solo borradores sin movimiento) |
| `onlyoffice_webhook.py` | 🤖 `GET /onlyoffice/documento` (ONLYOFFICE baja el .docx), 🤖 `POST /onlyoffice/callback` (ONLYOFFICE avisa cambios) |

En escritos, un recurso ajeno devuelve **404** (no 403), para no revelar que existe
(`_buscar_propio`).

### Expedientes y catálogos
| Archivo | Endpoints | Notas |
|---|---|---|
| `expedientes.py` | 👤 `GET`, `POST`, `GET /{id}`, `PATCH /{id}`, `DELETE /{id}`, `GET /{id}/puma/detalle`, `GET /{id}/puma/movimientos` | Sin ownership: cualquier logueado opera. `GET /expedientes?id_expediente_puma=a&id_expediente_puma=b` dice cuáles de PUMA ya existen localmente. Al consultar el detalle de PUMA se actualizan las copias (`CAMPOS_PUMA`). |
| `movimientos_expediente.py` | 👤 `GET`, `POST`, `POST /con-escrito` (crea movimiento + escrito), `GET /{id}`, `POST /{id}/escrito` (agregar escrito), `PATCH /{id}`, `DELETE /{id}` | El router solo traduce excepciones: `NoEncontradoError`→404, `ConflictoError`→409. La lógica está en `movimientos/service.py`. |
| `estados_movimiento.py` | 👤 `GET`, 👑 `POST` | |
| `tematicas.py`, `criterios_actuacion.py` | 👤 `GET`, `GET /{id}`; 👑 `POST`, `PATCH`, `DELETE` | CRUD de catálogo. |
| `usuarios.py` | 👤 `GET /usuarios` (para elegir destinatario/asignado), 👑 `PUT /usuarios/{id}/persona-puma` | |

### PUMA
| Archivo | Endpoints |
|---|---|
| `puma.py` | 👤 `GET /puma/mis-expedientes`, `GET /puma/expedientes/{id}/detalle`, `GET /puma/expedientes/{id}/movimientos`, `GET /puma/movimientos/{id}/archivos/{id_archivo}`, `GET /puma/organismos` |

El `id_persona` que se le manda a PUMA **siempre** sale del usuario logueado
(`user.id_persona_puma`): el cliente no puede pedir datos de otra persona.

### Firma
| Archivo | Endpoints |
|---|---|
| `firma.py` | 👤 `GET /firma/escritos` (finalizados para firmar), `GET /firma/escritos/{id}/firmas`, `GET /firma/escritos/{id}/pdf`, `GET /firma/carpetas`, `POST /firma/carpetas`, `GET /firma/carpetas/{id}`, `POST /firma/carpetas/{id}/token` (reemitir), `POST /firma/carpetas/{id}/cancelar` |
| `sync_firma.py` | 🤖 `POST /sync-firma/crear-carpeta`, `/recuperar-a-firmar`, `/guardar-firmados`, `/finalice-firma`. Todo con rate limit por IP. Acepta JSON o formulario estilo PHP (`Carpeta[pdfs][0][id]=...`) porque mantiene el contrato del sistema Yii original. |

### Auditoría
| Archivo | Endpoints |
|---|---|
| `auditoria.py` | 👑 `GET /auditoria/requests`, `/requests/{request_id}` (con sus cambios, acciones y llamadas), `/cambios`, `/cambios/modelos`, `/acciones`, `/llamadas` |

---

## 9. Módulo ONLYOFFICE y escritos

Es la parte más compleja. Tres archivos con responsabilidades separadas:

| Archivo | Responsabilidad |
|---|---|
| `onlyoffice/client.py` | **Cómo hablar** con ONLYOFFICE: firmar JWT, firmar URLs, mandar comandos, convertir, descargar. No conoce la DB. |
| `onlyoffice/service.py` | **Qué hacer** con un escrito: crearlo, guardarlo, procesar avisos, finalizarlo. Usa la DB y el client. |
| `onlyoffice/templates.py` | Rellenar plantillas `.docx`. |
| `routers/escritos.py` | Endpoints para el **navegador**. |
| `routers/onlyoffice_webhook.py` | Endpoints para **ONLYOFFICE**. |

### 9.1 Las tres direcciones del tráfico (la fuente #1 de bugs)

| Quién llama a quién | URL | En Docker |
|---|---|---|
| navegador → ONLYOFFICE (carga `api.js` y el editor) | `ONLYOFFICE_PUBLIC_URL` | `http://localhost:8081` |
| ONLYOFFICE → backend (baja el .docx, manda callbacks) | `APP_INTERNAL_URL` | `http://backend:8000` |
| backend → ONLYOFFICE (comandos, conversión, descarga) | `ONLYOFFICE_INTERNAL_URL` | `http://onlyoffice` |

`backend` y `onlyoffice` son nombres que solo existen **dentro de la red de Docker**. Por eso,
si corrés el backend fuera de Docker, ONLYOFFICE no lo encuentra y el editor no abre o no
guarda.

### 9.2 `templates.py` — plantillas
- `TIPOS`: `nota`, `informe`, `solicitud` (cada una con su `app/templates/<tipo>.docx`).
- Las plantillas tienen marcadores `${organismo}`, `${fecha}`, `${asunto}`… (sintaxis de PHPWord).
- `completar()` descomprime el `.docx` (es un ZIP de XMLs), cambia `${x}` por `{{ x }}`, lo vuelve
  a comprimir y lo renderiza con **docxtpl** (que usa Jinja).

### 9.3 `client.py` — `OnlyOfficeClient`
- **Singleton**: `init_client()` en el lifespan, `get_client()` como dependencia. Nunca hacer
  `OnlyOfficeClient(...)` a mano.
- `configuracion_editor(escrito, user)`: arma el JSON que el frontend le pasa al editor (tipo de
  documento, `key`, URL de descarga, URL de callback, permisos, idioma, personalización) y lo
  **firma con JWT** (`config["token"]`), así ONLYOFFICE sabe que viene de nosotros.
- `url_documento()` / `url_callback()`: URLs hacia el backend con una **firma HMAC** en la query
  (`?id=7&exp=...&firma=...`). La de documento vence en 1 hora; la de callback no vence.
  La clave HMAC se **deriva** del secreto (`"oolab-url-v1"`) para que una firma de URL nunca sirva
  como JWT.
- `comando({"c": "forcesave", ...})`: POST a `/command` de ONLYOFFICE (forzar guardado, cerrar
  sesión con `drop`).
- `convertir(ruta, "docx", "pdf")`: POST a `/converter/from-file`.
- `descargar_archivo(url)`: baja el archivo guardado; reescribe la URL a la red interna y
  verifica que empiece con `PK\x03\x04` (los bytes mágicos de un ZIP/.docx).

### 9.4 `service.py` — ciclo de vida

**Crear** (`crear_escrito`):
1. Si subieron un archivo (`.doc`, `.docx`, `.rtf`), lo convierte a `.docx` con ONLYOFFICE
   **antes** de tocar la DB.
2. Inserta el `Escrito`, le asigna `referencia = ESC-2026-0007` y un `doc_key` nuevo.
3. Escribe el archivo: el convertido o la plantilla rellenada.
4. Deja un `EscritoEvento` ("Creado desde la plantilla «Nota»").

**Abrir el editor** (`GET /escritos/{id}/editor-config`): devuelve la URL de `api.js` y la
config firmada. El frontend carga el editor, y ONLYOFFICE llama a `GET /onlyoffice/documento`
para bajarse el .docx.

**Guardar / finalizar** — el flujo más delicado:

```
 Navegador            Backend (request A)                ONLYOFFICE            Backend (request B)
    │ POST /guardar        │                                 │                         │
    │─────────────────────▶│ genera nonce, lo guarda en DB   │                         │
    │                      │ comando forcesave userdata=nonce│                         │
    │                      │────────────────────────────────▶│                         │
    │                      │                                 │ POST /onlyoffice/callback
    │                      │                                 │ status=6, userdata=nonce│
    │                      │                                 │────────────────────────▶│
    │                      │                                 │                         │ baja .docx,
    │                      │  polling a la DB cada 0,15 s    │                         │ lo guarda,
    │                      │  (hasta 25 s) esperando         │                         │ guardado_nonce_ok
    │                      │  guardado_nonce_ok == nonce     │                         │   = nonce
    │                      │◀──────────── lo ve en la DB ────────────────────────────────│
    │◀─── {ok: true} ──────│ si finalizar → estado="finalizado"                        │
```

Por qué así: la confirmación del guardado llega en **otro request** distinto (B), que puede
atenderlo otro proceso. Por eso se coordinan **por la DB** y no por variables en memoria.

Si en 25 s no llega la confirmación y se pidió finalizar, queda `finalizar_pendiente = 1` y se
finaliza cuando ONLYOFFICE avise el cierre de la sesión (status 2 o 4).

**Callbacks** (`procesar_aviso`), según el `status` que manda ONLYOFFICE:

| status | Significado | Qué hace el backend |
|---|---|---|
| 1 | Hay usuarios editando (o ya no) | actualiza `sesion_activa` |
| 2 | Se cerró la sesión con cambios | baja y guarda el archivo, **rota `doc_key`**, finaliza si estaba pendiente |
| 3 / 7 | Error de guardado | solo registra el evento |
| 4 | Se cerró sin cambios | `sesion_activa = 0`, finaliza si estaba pendiente |
| 6 | Guardado forzado | baja y guarda el archivo, marca `guardado_nonce_ok` |

Si el callback trae una `key` distinta al `doc_key` actual, se ignora a propósito (es de una
sesión vieja).

**Finalizar** (`finalizar_escrito`): `estado = "finalizado"`, fecha, y si había sesión abierta
manda `drop` a ONLYOFFICE. **Un escrito finalizado es inmutable** (ni el archivo ni la fila se
tocan más).

**Guardar el archivo** (`_almacenar`): escribe en un temporal y hace `rename` (escritura
atómica: nunca queda un archivo a medio escribir), y suma `version`.

### 9.5 `routers/onlyoffice_webhook.py` — validaciones
Estos endpoints no tienen usuario, así que validan **dos cosas**:
1. La firma HMAC de la URL (`firma_url_valida`).
2. El JWT que manda ONLYOFFICE (en el body o en el header), firmado con `ONLYOFFICE_JWT_SECRET`,
   y que su `operation` sea la esperada (`download` o `callback`).

Siempre responde `{"error": 0}` si procesó bien (es lo que ONLYOFFICE espera).

---

## 10. Módulo PUMA

PUMA es el sistema de expedientes judiciales externo. El backend actúa de **intermediario**: el
navegador nunca habla con PUMA directamente (así la apikey nunca sale del servidor).

### `puma/client.py` — `PumaClient`
- Singleton (`init_puma_client`, `get_puma_client`).
- Exige `https://`. Verificación TLS siempre activa; `PUMA_CA_BUNDLE` permite agregar una CA propia.
- Arma URLs del gateway: `{base}/{test|prod}-expjud-choique-{servicio}/expjud/api/v1/expediente/{ruta}`
  (el prefijo sale de `PUMA_RUN_MODE`).
- Métodos: `mis_expedientes`, `detalle_expediente`, `movimientos_expediente`,
  `archivo_movimiento`, `organismos` (este usa otra URL completa: `PUMA_ORGANISMOS_URL`).
- Valida antes de llamar (UUID de persona válido, id de expediente no vacío).
- Los errores son **excepciones tipadas**: `PumaConfigError`, `PumaValidacionError`,
  `PumaClienteError` (4xx), `PumaServidorError` (5xx, timeout, red, no-JSON).
- **Nunca loguea la apikey**: hay un filtro de logging que la reemplaza por `***`.
- Usa `ClienteAuditado`, así cada llamada queda en `auditcurl`.

### `puma/http.py` — puente con FastAPI
- `persona_puma(user)`: devuelve `user.id_persona_puma` o 400 si el usuario no tiene.
- `llamar_puma(coro, response)`: ejecuta la consulta, agrega el header `X-Puma-Url` (URL
  consultada con la apikey tapada, para mostrarla en el front) y traduce errores:
  validación→400, sin configurar→503, 403→403, 404→404, otros→502.

---

## 11. Módulo de movimientos de expediente

`movimientos/service.py` concentra la lógica para que el router quede finito.

- `crear`, `actualizar`, `borrar`, `listar`, `buscar`, `a_detalle` (arma la respuesta con
  estado y resumen del escrito).
- `_validar_referencias`: verifica que existan el expediente, el estado y el escrito, y que el
  escrito sea **del usuario** y no esté ya en otro movimiento.
- `crear_con_escrito`: valida el movimiento **antes** de crear el escrito; después crea el
  escrito y, si el vínculo falla, lo borra con `onlyoffice.service.descartar_escrito` (así no
  quedan escritos huérfanos).
- `agregar_escrito`: crea y vincula un escrito a un movimiento que no tenía.
- Al crear el escrito desde el movimiento se elige un **usuario destinatario**; en el escrito y
  en la plantilla se escribe su `name`.
- Al vincular un escrito existente se copian `tipo_escrito` y `asunto` si no vinieron.
- Vincular, desvincular o borrar el movimiento deja un `EscritoEvento` en el escrito.

---

## 12. Módulo de firma digital

Permite firmar digitalmente el PDF de escritos **finalizados** con un firmador de escritorio
(PJRN Firma Digital). Es un port del módulo `syncfirma` de Yii (ver `firma.md` en la raíz).

### El flujo completo
```
1. Usuario en /firma elige escritos finalizados → POST /firma/carpetas
   service.crear_carpeta:
     • valida (propios, finalizados, no en otra carpeta pendiente, máx. 50)
     • genera el PDF de cada uno con ONLYOFFICE (si no existía) → ESCRITOS_DIR/{id}/escrito.pdf
     • crea CarpetaFirma + CarpetaFirmaDocumento
     • emite un JWT para la carpeta y guarda solo su HASH
2. El navegador baja un archivo .cp-sign ({"version": 3, "request_token": <jwt>});
   el sistema operativo lo abre con el firmador.
3. El firmador llama POST /sync-firma/recuperar-a-firmar con Bearer <jwt>
   → recibe los PDF en base64.
4. El usuario firma con su certificado; el firmador llama POST /sync-firma/guardar-firmados
   con los PDF firmados y los datos del certificado en headers X-Certificate-*.
   service.guardar_firmados: valida cada PDF (que sea PDF, que tenga /ByteRange = firma),
   lo guarda en ESCRITOS_DIR/{id}/firmas/ y crea una fila FirmaEscrito.
5. POST /sync-firma/finalice-firma → carpeta completada, token revocado.
```

El escrito (fila y `.docx`) **no se toca**: las firmas son archivos y filas aparte. Si se firma
de nuevo, se firma sobre el último PDF firmado (firmas sucesivas).

### Archivos
- `firma/tokens.py`: emite y valida el JWT de la carpeta. Dos modos:
  - **HS256** (secreto compartido, `aud="syncfirma"`).
  - **RS256** si hay `FIRMA_RSA_CLAVE_PRIVADA` (el formato que exige el firmador PJRN,
    `aud="firmadigital-desktop"`, con `kid` e `iss` configurables).
  Solo el hash del token se guarda en la carpeta: reemitir cambia el hash y el anterior deja de
  servir.
- `firma/limite.py`: rate limit (por defecto 10 pedidos por IP cada 60 s) con un **upsert
  atómico** de Postgres en `firma_limite` (funciona aunque haya varios procesos). Responde 429 y
  headers `X-Rate-Limit-*`.
- `firma/service.py`: toda la lógica (carpetas, PDF base, vencimientos, validación de acceso,
  guardado de firmados). Usa `audit()` para dejar acciones como `firma.carpeta.created`.
- `routers/firma.py`: endpoints para la pantalla web.
- `routers/sync_firma.py`: endpoints para el firmador; la dependencia `identidad_firma` exige el
  Bearer, lo valida con `tokens.validar` y registra al usuario en la auditoría.

---

## 13. Módulo de auditoría

Inspirado en Yii2Audit. Cuatro "paneles", cuatro tablas:

| Qué | Dónde se genera | Tabla |
|---|---|---|
| Cada request que escribe | `audit/middleware.py` | `auditentry` |
| Cada cambio de fila | `audit/trail.py` | `audittrail` |
| Acciones de negocio con nombre | `audit/__init__.py` → `audit(session, "x.y", obj, ...)` | `auditlog` |
| Cada llamada a PUMA/ONLYOFFICE | `audit/http.py` → `ClienteAuditado` | `auditcurl` |

Cómo se enlazan: todas comparten el **`request_id`** del pedido que las originó, así en
`/auditoria/requests/{request_id}` se ve todo junto.

### `audit/contexto.py`
Define `ContextoAudit` (request_id, user_id, lista de llamadas) guardado en una **ContextVar**:
una variable "global" pero independiente para cada request concurrente. Es un objeto mutable a
propósito: las dependencias sincrónicas corren en otro hilo con una *copia* del contexto, y
mutar el objeto sí se ve afuera (reasignar la variable no).

### `audit/middleware.py`
Middleware **ASGI puro** (más bajo nivel que `BaseHTTPMiddleware`, para no romper la
propagación del contexto). Crea el contexto, captura el status de la respuesta, y al final
—si el método está en `AUDIT_METODOS` o hubo llamadas externas— graba el `AuditEntry` y los
`AuditCurl` en un hilo aparte. Si falla, solo lo loguea: **la auditoría nunca rompe un request**.

### `audit/trail.py`
Un listener global de SQLAlchemy `after_flush`: después de cada flush recorre
`session.new / dirty / deleted` y graba `{campo: [viejo, nuevo]}`. Excluye las tablas de
auditoría y `escritoevento`; oculta valores sensibles (`password_hash`, nonces, `doc_key`);
ignora `updated_at`. Va en la misma transacción que el cambio (si hay rollback, no queda).
No ve updates masivos ni cascadas que hace Postgres solo.

### `audit/http.py` — `ClienteAuditado`
Subclase de `httpx.AsyncClient` que, en cada `send`, arma un `AuditCurl` con URL, headers y
body enviados, y status, headers y body recibidos (o el error). Enmascara `apikey`, `token`,
`firma`, `password`, `secret` y headers como `Authorization`. No guarda bodies binarios (solo
el tamaño). **Cualquier cliente nuevo hacia un servicio externo debe ser un `ClienteAuditado`.**

---

## 14. Seguridad: los cuatro tipos de autenticación

| Quién llama | Cómo se autentica | Dónde se valida |
|---|---|---|
| Usuario (navegador) | JWT HS256 con `JWT_SECRET` en `Authorization: Bearer` | `auth.get_current_user` |
| Admin | Lo mismo + `user.is_admin` | `auth.get_current_admin` |
| ONLYOFFICE | Firma HMAC en la URL + JWT con `ONLYOFFICE_JWT_SECRET` + chequeo de `operation` | `routers/onlyoffice_webhook.py` |
| Firmador de escritorio | JWT propio por carpeta (HS256 o RS256), hash guardado en la carpeta, rate limit por IP | `routers/sync_firma.py` + `firma/tokens.py` + `firma/limite.py` |

Otras medidas:
- Contraseñas con bcrypt.
- Ownership: escritos ajenos → 404; posts ajenos → 403.
- Archivos: nombres aleatorios en disco, verificación de magic bytes (`PK\x03\x04` para docx,
  `%PDF-` para pdf), escritura atómica.
- Secretos fuera del repo (`.env`, `backend/secrets/`).

---

## 15. Tests

- Se corren con `make test` (pytest **dentro** del contenedor; el stack tiene que estar arriba).
- Usan la **DB de desarrollo**, no una aparte. Para no ensuciarla:
  - `tests/limpieza.py` (`Registro`) anota cada INSERT del ORM hecho durante la corrida y lo
    borra al final (incluidas las carpetas de escritos). Los INSERT con Core (`insert(...)`)
    no se anotan: los borra cada test.
  - `conftest.py` apaga la auditoría salvo en tests marcados `@pytest.mark.audit`.
- `tests/puma_utils.py` provee un PUMA falso (un `Handler` para un transporte httpx de prueba),
  así los tests no salen a internet.
- `TestClient` de FastAPI permite hacer requests a la app sin levantar un servidor.

---

## 16. Cómo se levanta todo (Docker y make)

### `docker-compose.yml` (en la raíz)
Define 4 servicios en la red `app_net`:
- **db**: Postgres 16, usuario/clave `dev`/`dev`, base `blog`, datos en el volumen `postgres_data`.
- **onlyoffice**: Document Server 10 con JWT activado; tarda ~2:30 min la primera vez.
- **backend**: se construye con `backend/Dockerfile`. Monta `./backend` en `/app` (por eso
  `--reload` recarga al guardar un archivo). Espera a que db y onlyoffice estén *healthy*. Al
  arrancar: `alembic upgrade head` y después `uvicorn ... --reload`.
- **frontend**: Next.js con `pnpm dev`.

### `backend/Dockerfile`
Imagen `python:3.12-slim` + `uv`; instala dependencias de sistema para psycopg, copia
`pyproject.toml`/`uv.lock` primero (para aprovechar la caché de Docker) y hace `uv sync`.

### Comandos más usados (desde la raíz)
```bash
make setup                      # primera vez: genera .env con secretos y levanta todo
make up / make down             # levantar / bajar (los datos se conservan)
make logs                       # ver logs
make test                       # tests
make lint && make fmt           # ruff
make migration m="descripcion"  # generar migración (¡revisarla!)
make migrate / make migrate-down
make psql                       # consola SQL
make admin email=x@y.com        # hacer admin a un usuario
make estado                     # estado de contenedores + conectividad backend → onlyoffice
```
> ⚠️ `make limpiar` borra **todo** (DB, archivos, caché de ONLYOFFICE).

Tras cambiar `pyproject.toml`: `docker compose up -d --build -V backend` (el `-V` recrea el
volumen de `.venv`; sin eso sigue con las dependencias viejas).

---

## 17. Diagrama de dependencias entre archivos

Quién importa a quién (de arriba hacia abajo):

```
                                   main.py
          ┌──────────────┬────────────┼──────────────┬───────────────────┐
          ▼              ▼            ▼              ▼                   ▼
      routers/*    audit/middleware  audit/trail  onlyoffice/client   puma/client
          │              │               │              │                 │
          │              └──────┬────────┘              └────────┬────────┘
          │                     ▼                                ▼
          │               audit/contexto ◀──────────────── audit/http (ClienteAuditado)
          │
          ├── auth.py ──────────▶ db.py ──▶ config.py
          │      └──────────────▶ models.py
          │
          ├── escritos.py, onlyoffice_webhook.py ──▶ onlyoffice/service ──▶ onlyoffice/client
          │                                                └──────────────▶ onlyoffice/templates
          │
          ├── movimientos_expediente.py ──▶ movimientos/service ──▶ onlyoffice/service
          │
          ├── expedientes.py, puma.py ──▶ puma/http ──▶ puma/client
          │
          ├── firma.py, sync_firma.py ──▶ firma/service ──▶ firma/tokens
          │                                    ├─────────▶ onlyoffice/client (PDF)
          │                                    ├─────────▶ onlyoffice/service (eventos)
          │                                    └─────────▶ audit (audit())
          │      sync_firma.py ──▶ firma/limite
          │
          └── auditoria.py ──▶ models (AuditEntry/Trail/Log/Curl)

  Todos terminan usando: models.py, db.py, config.py
```

Regla general de capas:

```
  router  (traduce HTTP ⇄ Python: valida entrada, convierte errores en HTTPException)
     │
  service (lógica de negocio: reglas, estados, eventos)
     │
  client  (habla con un servicio externo: URLs, JWT, HTTP)
     │
  models / db (persistencia)
```

---

## 18. Glosario rápido

| Término | Significado |
|---|---|
| **ASGI** | Estándar de servidores web asíncronos en Python (Uvicorn lo implementa, FastAPI lo usa). |
| **Callback / webhook** | Un servicio externo que *nos llama a nosotros* para avisar algo (ONLYOFFICE al guardar). |
| **CORS** | Permiso que da la API para que un navegador en otro origen la use. |
| **`doc_key`** | Identificador de la sesión de edición en ONLYOFFICE. Si cambia el archivo fuera del editor, hay que generar una nueva (`_nueva_clave`), si no ONLYOFFICE muestra su copia en caché. |
| **Forcesave** | Orden a ONLYOFFICE de guardar ya, sin esperar a que se cierre el editor. |
| **HMAC** | Firma de un texto con una clave secreta; acá se usa para firmar URLs. |
| **Idempotente** | Que hacerlo dos veces da lo mismo que una. |
| **JSONB** | Tipo de Postgres para guardar JSON indexable. |
| **Magic bytes** | Primeros bytes de un archivo que identifican su tipo real. |
| **Nonce** | Valor aleatorio de un solo uso; acá identifica un pedido de guardado. |
| **ORM** | Mapeo objeto-relacional: clases Python ⇄ tablas SQL. |
| **Pool de conexiones** | Conexiones a la DB abiertas y reutilizables. |
| **Rate limit** | Tope de pedidos por tiempo para evitar abusos. |
| **Upsert** | INSERT que, si la fila ya existe, la actualiza. |
| **UUID** | Identificador único de 128 bits (`3f2c...-...`), usado como PK en varias tablas y por PUMA. |

---

### ¿Por dónde empezar a leer el código?

1. `app/main.py` → ver cómo se arma todo.
2. `app/config.py` y `app/db.py` → configuración y DB.
3. `app/models.py` → qué datos existen.
4. `app/auth.py` + `app/routers/auth.py` → un flujo simple completo.
5. `app/routers/posts.py` → un CRUD típico.
6. `app/routers/escritos.py` → `app/onlyoffice/service.py` → `app/onlyoffice/client.py` → la parte compleja.
7. `app/audit/` → cómo se registra todo por detrás.

Y tené abierto **http://localhost:8000/docs** mientras leés: podés probar cada endpoint desde ahí
(botón *Authorize*: en `username` poné tu **email** y en `password` tu contraseña).
