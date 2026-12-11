"""Entrypoint de la aplicación FastAPI."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.audit.middleware import AuditMiddleware
from app.audit.trail import activar_trail
from app.config import settings
from app.onlyoffice.client import close_client, init_client
from app.puma.client import close_puma_client, init_puma_client
from app.routers import (
    attachments,
    auditoria,
    auth,
    categories,
    comments,
    criterios_actuacion,
    dictamenes,
    escritos,
    estados_movimiento,
    expedientes,
    firma,
    movimientos_expediente,
    onlyoffice_webhook,
    posts,
    puma,
    sync_firma,
    tematicas,
    usuarios,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Cliente HTTP compartido hacia ONLYOFFICE
    init_client()
    # Cliente HTTPS compartido hacia la API de PUMA
    init_puma_client()
    # Carpetas de almacenamiento
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.ESCRITOS_DIR).mkdir(parents=True, exist_ok=True)
    yield
    await close_client()
    await close_puma_client()


app = FastAPI(
    title="Blog API + ONLYOFFICE",
    description="Starter con posts, comments, attachments y escritos editables.",
    version="0.2.0",
    lifespan=lifespan,
)

activar_trail()

# Se agrega antes que CORS para quedar adentro: los preflight OPTIONS no llegan acá.
app.add_middleware(AuditMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Content-Disposition: nombre del archivo en las descargas.
    # X-Puma-Url: URL consultada a PUMA (apikey enmascarada), se muestra en el front.
    expose_headers=["Content-Disposition", "X-Puma-Url"],
)

app.include_router(auth.router)
app.include_router(categories.router)
app.include_router(posts.router)
app.include_router(comments.router)
app.include_router(attachments.router)
app.include_router(escritos.router)
app.include_router(expedientes.router)
app.include_router(movimientos_expediente.router)
app.include_router(estados_movimiento.router)
app.include_router(onlyoffice_webhook.router)
app.include_router(puma.router)
app.include_router(tematicas.router)
app.include_router(criterios_actuacion.router)
app.include_router(dictamenes.router)
app.include_router(usuarios.router)
app.include_router(auditoria.router)
app.include_router(firma.router)
app.include_router(sync_firma.router)


@app.get("/", tags=["root"])
def root() -> dict[str, str]:
    return {"status": "ok", "docs": "/docs"}
