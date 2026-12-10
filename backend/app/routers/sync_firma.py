"""API del firmador externo. Port de syncfirma `controllers/ApiController.php`.

Mismas rutas y mismos cuerpos que el módulo Yii, para que el firmador de escritorio funcione
sin cambios apuntando a este backend:

  POST /sync-firma/crear-carpeta       (usuario logueado) {"escrito_ids": [...]}
  POST /sync-firma/recuperar-a-firmar  (token de firma)   {"Carpeta": {"id": ...}}
  POST /sync-firma/guardar-firmados    (token de firma)   {"Carpeta": {"id", "pdfs": [{id, arch}]}}
  POST /sync-firma/finalice-firma      (token de firma)   {"Carpeta": {"id": ...}}

El cuerpo puede venir como JSON o como formulario con la notación de PHP
(`Carpeta[id]=...&Carpeta[pdfs][0][id]=...`). Los errores son `{"detail": "..."}` (FastAPI),
no el `{name, message, code, status}` de Yii.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlmodel import Session

from app.audit.contexto import registrar_usuario
from app.auth import get_current_user
from app.db import get_session
from app.firma import service, tokens
from app.firma.limite import limitar_por_ip
from app.models import User
from app.onlyoffice.client import OnlyOfficeClient, get_client

router = APIRouter(
    prefix="/sync-firma", tags=["sync-firma"], dependencies=[Depends(limitar_por_ip)]
)


# ---------- autenticación del firmador ----------


def identidad_firma(request: Request) -> tokens.IdentidadFirma:
    """Equivale a `HttpBearerAuth` + `JwtIdentity`: exige `Authorization: Bearer <jwt>`."""
    no_autorizado = {"WWW-Authenticate": "Bearer"}
    auth = request.headers.get("Authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Falta el token de firma.", headers=no_autorizado)
    try:
        identidad = tokens.validar(auth[7:].strip())
    except tokens.TokenFirmaError as e:
        raise HTTPException(401, e.detalle, headers=no_autorizado) from e
    registrar_usuario(identidad.user_id)  # el AuditEntry del request queda a su nombre
    return identidad


# ---------- cuerpo JSON o formulario estilo PHP ----------


def _a_listas(valor: Any) -> Any:
    """{"0": a, "1": b} -> [a, b] (así arma PHP los arrays de un formulario)."""
    if isinstance(valor, dict):
        valor = {k: _a_listas(v) for k, v in valor.items()}
        if valor and all(k.isdigit() for k in valor):
            return [valor[k] for k in sorted(valor, key=int)]
    return valor


def _anidar(pares: list[tuple[str, Any]]) -> dict[str, Any]:
    """`Carpeta[pdfs][0][id]=x` -> {"Carpeta": {"pdfs": [{"id": "x"}]}}."""
    raiz: dict[str, Any] = {}
    for clave, valor in pares:
        partes = re.findall(r"[^\[\]]+", clave)
        if not partes:
            continue
        nodo = raiz
        for parte in partes[:-1]:
            nodo = nodo.setdefault(parte, {})
            if not isinstance(nodo, dict):
                break
        else:
            nodo[partes[-1]] = valor
    return _a_listas(raiz)


async def _cuerpo(request: Request) -> dict[str, Any]:
    tipo = request.headers.get("content-type", "")
    try:
        if "json" in tipo:
            datos = await request.json()
        else:
            form = await request.form()
            datos = _anidar([(k, v) for k, v in form.multi_items() if isinstance(v, str)])
    except ValueError as e:
        raise HTTPException(400, "El cuerpo del pedido no se pudo leer.") from e
    if not isinstance(datos, dict):
        raise HTTPException(400, "El cuerpo del pedido tiene que ser un objeto.")
    return datos


def _carpeta_del_cuerpo(datos: dict[str, Any]) -> dict[str, Any]:
    carpeta = datos.get("Carpeta")
    if not isinstance(carpeta, dict) or not carpeta.get("id"):
        raise HTTPException(400, "Falta el id de la carpeta.")
    return carpeta


def _validar(session: Session, identidad: tokens.IdentidadFirma, carpeta_id: str):
    try:
        return service.validar_acceso(session, identidad, str(carpeta_id))
    except service.NoEncontradoError as e:
        raise HTTPException(404, str(e)) from e
    except service.ProhibidoError as e:
        raise HTTPException(403, str(e)) from e


# ---------- endpoints ----------


class CrearCarpetaIn(BaseModel):
    escrito_ids: list[int]


@router.post("/crear-carpeta")
async def crear_carpeta(
    body: CrearCarpetaIn,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
    client: OnlyOfficeClient = Depends(get_client),
) -> dict[str, Any]:
    """Como `actionCrearCarpeta` (con `escrito_ids` en vez de `legajo_acto_ids`). Además
    devuelve el token de firma, que en Yii se emitía en otra parte."""
    try:
        creada = await service.crear_carpeta(session, client, user, body.escrito_ids)
    except service.NoEncontradoError as e:
        raise HTTPException(404, str(e)) from e
    except (service.ConflictoError, ValueError) as e:
        raise HTTPException(400, str(e)) from e
    return {
        "success": True,
        "carpeta_id": str(creada.carpeta.id),
        "expires_at": creada.carpeta.expires_at.strftime("%Y-%m-%d %H:%M:%S"),
        "document_count": len(body.escrito_ids),
        "token": creada.token,
    }


@router.post("/recuperar-a-firmar")
async def recuperar_a_firmar(
    request: Request,
    session: Session = Depends(get_session),
    identidad: tokens.IdentidadFirma = Depends(identidad_firma),
) -> dict[str, Any]:
    """Devuelve `{"data": [{"id", "arch"}]}` con cada PDF en base64."""
    datos = _carpeta_del_cuerpo(await _cuerpo(request))
    carpeta = _validar(session, identidad, datos["id"])
    return {"data": service.documentos_para_firmar(session, carpeta)}


@router.post("/guardar-firmados")
async def guardar_firmados(
    request: Request,
    session: Session = Depends(get_session),
    identidad: tokens.IdentidadFirma = Depends(identidad_firma),
) -> JSONResponse:
    """Recibe los PDF firmados. Datos del certificado en los headers X-Certificate-*."""
    datos = _carpeta_del_cuerpo(await _cuerpo(request))
    pdfs = datos.get("pdfs")
    if not isinstance(pdfs, list) or not pdfs:
        raise HTTPException(400, "Faltan los PDF firmados.")
    carpeta = _validar(session, identidad, datos["id"])
    h = request.headers
    cert = service.Certificado(
        cn=h.get("X-Certificate-CN"),
        serial=h.get("X-Certificate-Serial"),
        emisor=h.get("X-Certificate-Issuer"),
        huella=h.get("X-Certificate-Fingerprint"),
    )
    cuerpo, codigo = service.guardar_firmados(session, carpeta, pdfs, cert)
    return JSONResponse(cuerpo, status_code=codigo)


@router.post("/finalice-firma", status_code=status.HTTP_200_OK)
async def finalice_firma(
    request: Request,
    session: Session = Depends(get_session),
    identidad: tokens.IdentidadFirma = Depends(identidad_firma),
) -> Response:
    """Cierra la sesión: queda completada y el token revocado. Responde 200 sin cuerpo."""
    datos = _carpeta_del_cuerpo(await _cuerpo(request))
    carpeta = _validar(session, identidad, datos["id"])
    service.finalizar(session, carpeta)
    return Response(status_code=200)
