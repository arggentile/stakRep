"""Endpoints llamados por el Document Server (no por el navegador).

Estos requests NO traen sesión del usuario. Se autentican con firma HMAC
en la URL + JWT firmado con el secreto compartido.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import FileResponse, JSONResponse
from sqlmodel import Session

from app.db import get_session
from app.models import Escrito
from app.onlyoffice import service
from app.onlyoffice.client import OnlyOfficeClient, OnlyOfficeError, get_client

router = APIRouter(prefix="/onlyoffice", tags=["onlyoffice-webhook"])


def _token_de_cabecera(
    authorization: str | None, client: OnlyOfficeClient
) -> dict[str, Any] | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    try:
        return client.verificar(authorization.split(" ", 1)[1].strip())
    except OnlyOfficeError as e:
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Token no válido: {e}") from e


def _exigir_operacion(token: dict[str, Any], esperada: str) -> None:
    # Desde v10 ONLYOFFICE declara 'operation' en el token; si viene debe coincidir.
    if "operation" in token and token["operation"] != esperada:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Token de otra operación.")


@router.get("/documento")
def documento(
    id: int,
    exp: int,
    firma: str,
    authorization: str | None = Header(None),
    session: Session = Depends(get_session),
    client: OnlyOfficeClient = Depends(get_client),
) -> FileResponse:
    """ONLYOFFICE descarga el .docx al abrir el editor."""
    if not client.firma_url_valida("documento", id, exp, firma):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Firma de URL no válida o vencida.")

    token = _token_de_cabecera(authorization, client)
    if token is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Falta el token de ONLYOFFICE.")
    _exigir_operacion(token, "download")

    esc = session.get(Escrito, id)
    if esc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el escrito.")
    ruta = service.ruta_archivo(esc)
    if not ruta.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El escrito no tiene archivo.")

    return FileResponse(
        ruta,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename="escrito.docx",
    )


@router.post("/callback")
async def callback(
    id: int,
    firma: str,
    request: Request,
    authorization: str | None = Header(None),
    session: Session = Depends(get_session),
    client: OnlyOfficeClient = Depends(get_client),
) -> JSONResponse:
    """ONLYOFFICE avisa cada cambio de estado. Debe responder {"error": 0}."""
    if not client.firma_url_valida("callback", id, 0, firma):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Firma de URL no válida.")

    try:
        cuerpo = await request.json()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El cuerpo no es JSON.") from e

    if not isinstance(cuerpo, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El cuerpo no es un objeto JSON.")

    # Preferimos el token del cuerpo; si no, usamos el del header.
    aviso: dict[str, Any]
    if isinstance(cuerpo.get("token"), str):
        try:
            aviso = client.verificar(cuerpo["token"])
        except OnlyOfficeError as e:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Token no válido: {e}") from e
        _exigir_operacion(aviso, "callback")
    else:
        token = _token_de_cabecera(authorization, client)
        if token is None or not isinstance(token.get("payload"), dict):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Falta el token de ONLYOFFICE.")
        _exigir_operacion(token, "callback")
        aviso = token["payload"]

    esc = session.get(Escrito, id)
    if esc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe el escrito.")

    await service.procesar_aviso(session, client, esc, aviso)
    return JSONResponse({"error": 0})
