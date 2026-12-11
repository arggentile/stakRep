"""Entrypoint de la aplicación FastAPI."""

# asynccontextmanager: permite crear una función con `yield` que ejecuta código al iniciar
# y código de limpieza al cerrar la aplicación.
from contextlib import asynccontextmanager
# Path: manejo moderno y multiplataforma de rutas y directorios del sistema de archivos.
from pathlib import Path

# FastAPI: clase principal que crea el servidor web / API.
from fastapi import FastAPI
# CORSMiddleware: filtro de seguridad que permite que un frontend (ej. localhost:3000)
# consuma esta API desde el navegador.
from fastapi.middleware.cors import CORSMiddleware

# Importaciones internas del proyecto:
from app.audit.middleware import AuditMiddleware         # Middleware que graba peticiones en AuditEntry
from app.audit.trail import activar_trail                # Activa los eventos de SQLAlchemy para auditar cambios en DB
from app.config import settings                          # Objeto con todas las variables del .env
from app.onlyoffice.client import close_client, init_client           # Gestión de cliente HTTP hacia ONLYOFFICE
from app.puma.client import close_puma_client, init_puma_client       # Gestión de cliente HTTPS hacia PUMA

# Importa todos los módulos de rutas (cada uno contiene endpoints agrupados por recurso)
from app.routers import (
    adjuntos,
    attachments,
    auditoria,
    auth,
    criterios_actuacion,
    dictamenes,
    escritos,
    estados_movimiento,
    expedientes,
    firma,
    movimientos_expediente,
    onlyoffice_webhook,
    puma,
    sync_firma,
    tematicas,
    usuarios,
)


# ---------- Ciclo de Vida (Startup / Shutdown) ----------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Reemplaza a los viejos eventos `@app.on_event("startup")` y `@app.on_event("shutdown")`.
    Todo lo que está ANTES del `yield` corre una única vez cuando arranca Uvicorn.
    Todo lo que está DESPUÉS del `yield` corre una única vez cuando se detiene el servidor.
    """
    # 1. Abre pools de conexiones HTTPX persistentes (reutilizan TCP/TLS en lugar de abrir uno por request)
    init_client()
    init_puma_client()

    # 2. Crea los directorios de almacenamiento en disco si no existen:
    #    - parents=True: crea carpetas intermedias si faltan (ej. ./storage/escritos)
    #    - exist_ok=True: no lanza error si la carpeta ya estaba creada
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.ESCRITOS_DIR).mkdir(parents=True, exist_ok=True)

    yield  # Punto de pausa: aquí la aplicación queda encendida atendiendo peticiones HTTP

    # 3. Cierre elegante (graceful shutdown): libera sockets y memoria de los clientes externos
    await close_client()
    await close_puma_client()


# ---------- Instancia de la Aplicación ----------
# Crea la aplicación FastAPI y genera automáticamente la documentación OpenAPI (/docs y /redoc)
app = FastAPI(
    title="Blog API + ONLYOFFICE",
    description="Expedientes, movimientos, escritos editables y firma digital.",
    version="0.2.0",
    lifespan=lifespan,  # Conecta el ciclo de vida definido arriba
)

# Engancha listeners globales a la sesión de SQLAlchemy (before_flush / after_commit)
# para registrar automáticamente en `AuditTrail` cada insert, update o delete.
activar_trail()


# ---------- Middlewares (Capas que interceptan cada Request/Response) ----------
# IMPORTANTE: En FastAPI/Starlette, los middlewares funcionan como capas de cebolla:
# el ÚLTIMO que se agrega con `add_middleware` es el PRIMERO en recibir la petición entrante.

# Capa interna: registra métricas (método, ruta, status, duración en ms, user_id) en `AuditEntry`.
app.add_middleware(AuditMiddleware)

# Capa externa: maneja los headers CORS. Al estar por fuera de `AuditMiddleware`,
# responde directamente a las peticiones preflight `OPTIONS` del navegador sin ensuciar la auditoría.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,  # Lista de orígenes permitidos (ej. ["http://localhost:3000"])
    allow_credentials=True,               # Autoriza envío de credenciales / Authorization headers
    allow_methods=["*"],                  # Habilita todos los verbos HTTP (GET, POST, PATCH, DELETE, etc.)
    allow_headers=["*"],                  # Permite cualquier header enviado por el cliente
    # Por seguridad, los navegadores ocultan headers custom de la respuesta al JavaScript del frontend.
    # `expose_headers` habilita explícitamente leer:
    # - Content-Disposition: para que el front sepa el nombre real del archivo al descargar
    # - X-Puma-Url: para mostrar en pantalla qué URL exacta se consultó a PUMA
    # - X-Total-Count: total de filas de los listados paginados (app/paginacion.py)
    expose_headers=["Content-Disposition", "X-Puma-Url", "X-Total-Count"],
)


# ---------- Registro de Routers ----------
# Conecta cada APIRouter al árbol de rutas principal de la aplicación
app.include_router(auth.router)                    # /auth (login, registro, perfil)
app.include_router(attachments.router)             # /attachments/{id}/download
app.include_router(adjuntos.router)                # Adjuntos de expedientes y movimientos
app.include_router(escritos.router)                # /escritos (documentos editables)
app.include_router(expedientes.router)             # /expedientes (gestión local vinculada a PUMA)
app.include_router(movimientos_expediente.router)  # /movimientos-expediente (actuaciones)
app.include_router(estados_movimiento.router)      # /estados-movimiento (catálogo de estados)
app.include_router(onlyoffice_webhook.router)      # Callback que llama ONLYOFFICE al guardar un .docx
app.include_router(puma.router)                    # Proxy / consultas hacia la API externa PUMA
app.include_router(tematicas.router)               # Catálogo de temáticas
app.include_router(criterios_actuacion.router)     # Catálogo de criterios de actuación
app.include_router(dictamenes.router)              # /dictamenes (nro/año de escritos finalizados)
app.include_router(usuarios.router)                # Administración de usuarios
app.include_router(auditoria.router)               # Consulta de logs de auditoría
app.include_router(firma.router)                   # Creación y gestión de carpetas de firma (frontend)
app.include_router(sync_firma.router)              # Endpoints consumidos por la app de escritorio firmadora


# ---------- Endpoint Raíz ----------
@app.get("/", tags=["root"])
def root() -> dict[str, str]:
    """Ruta base para comprobar rápidamente si el servidor está levantado (healthcheck)."""
    return {"status": "ok", "docs": "/docs"}
