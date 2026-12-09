"""Cliente para ONLYOFFICE Docs. Port de components/OnlyOffice.php.

Tres sentidos del tráfico:
  - navegador -> ONLYOFFICE: public_url (de ahí se carga api.js y el editor)
  - ONLYOFFICE -> app: app_internal_url (descarga del doc y callback de guardado)
  - app -> ONLYOFFICE: internal_url (forcesave, drop, converter)

Los callbacks de ONLYOFFICE no traen sesión del usuario: se validan con
firma HMAC en la URL + JWT firmado con el secreto compartido.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
from typing import Any
from urllib.parse import urlencode, urlparse

import httpx
from jose import JWTError, jwt

from app.audit.http import ClienteAuditado
from app.config import settings


class OnlyOfficeError(RuntimeError):
    pass


class OnlyOfficeClient:
    """Instanciar una sola vez en el lifespan de FastAPI."""

    def __init__(
        self,
        *,
        public_url: str,
        internal_url: str,
        app_internal_url: str,
        jwt_secret: str,
        lang: str = "es",
        region: str = "es-ES",
        vigencia_descarga: int = 3600,
        timeout: float = 20.0,
    ) -> None:
        if len(jwt_secret) < 32:
            raise ValueError("ONLYOFFICE_JWT_SECRET debe tener al menos 32 caracteres.")

        self.public_url = public_url.rstrip("/")
        self.internal_url = internal_url.rstrip("/")
        self.app_internal_url = app_internal_url.rstrip("/")
        self.jwt_secret = jwt_secret
        self.lang = lang
        self.region = region
        self.vigencia_descarga = vigencia_descarga
        self.timeout = timeout

        self._http = ClienteAuditado(
            servicio="onlyoffice", timeout=timeout, follow_redirects=False
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------
    # Navegador -> ONLYOFFICE
    # ------------------------------------------------------------------
    def url_api_js(self) -> str:
        return f"{self.public_url}/web-apps/apps/api/documents/api.js"

    def configuracion_editor(self, escrito: Any, user: Any) -> dict[str, Any]:
        """Config del editor firmada con JWT. Las funciones de 'events' las agrega el front."""
        config = {
            "documentType": "word",
            "type": "desktop",
            "width": "100%",
            "height": "100%",
            "document": {
                "fileType": "docx",
                "key": escrito.doc_key,
                "title": (f"{escrito.referencia} - {escrito.asunto}")[:120] + ".docx",
                "url": self.url_documento(escrito),
                "permissions": {
                    "edit": True,
                    "download": True,
                    "print": True,
                    "chat": False,
                    "protect": False,
                },
            },
            "editorConfig": {
                "mode": "edit",
                "lang": self.lang,
                "region": self.region,
                "callbackUrl": self.url_callback(escrito),
                "user": {
                    "id": f"u{user.id}",
                    "name": user.name,
                },
                "coEditing": {"mode": "fast", "change": False},
                "customization": {
                    "autosave": True,
                    "forcesave": True,
                    "compactHeader": True,
                    "toolbarHideFileName": True,
                    "hideRightMenu": True,
                    "integrationMode": "embed",
                    "uiTheme": "theme-white",
                    "unit": "cm",
                    "help": False,
                    "feedback": False,
                    "suggestFeature": False,
                    "plugins": False,
                    "macros": False,
                    "features": {"featuresTips": False},
                },
            },
        }
        config["token"] = self.firmar(config)
        return config

    # ------------------------------------------------------------------
    # JWT compartido con ONLYOFFICE
    # ------------------------------------------------------------------
    def firmar(self, payload: dict[str, Any]) -> str:
        return jwt.encode(payload, self.jwt_secret, algorithm="HS256")

    def verificar(self, token: str) -> dict[str, Any]:
        """Lanza JWTError si el token no es válido o venció."""
        try:
            return jwt.decode(
                token,
                self.jwt_secret,
                algorithms=["HS256"],
                options={"verify_exp": True, "verify_signature": True, "leeway": 60},
            )
        except JWTError as e:
            raise OnlyOfficeError(f"JWT inválido: {e}") from e

    # ------------------------------------------------------------------
    # ONLYOFFICE -> app: URLs firmadas
    # ------------------------------------------------------------------
    def url_documento(self, escrito: Any) -> str:
        exp = int(time.time()) + self.vigencia_descarga
        qs = urlencode(
            {
                "id": escrito.id,
                "exp": exp,
                "firma": self.firma_url("documento", escrito.id, exp),
            }
        )
        return f"{self.app_internal_url}/onlyoffice/documento?{qs}"

    def url_callback(self, escrito: Any) -> str:
        """La URL de callback no vence: puede llegar horas después."""
        qs = urlencode(
            {
                "id": escrito.id,
                "firma": self.firma_url("callback", escrito.id, 0),
            }
        )
        return f"{self.app_internal_url}/onlyoffice/callback?{qs}"

    def firma_url(self, accion: str, id: int, exp: int = 0) -> str:
        """HMAC con clave derivada: una firma de URL nunca sirve como JWT."""
        clave = hmac.new(self.jwt_secret.encode(), b"oolab-url-v1", hashlib.sha256).digest()
        firma = hmac.new(clave, f"{accion}|{id}|{exp}".encode(), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(firma).rstrip(b"=").decode()

    def firma_url_valida(self, accion: str, id: int, exp: int, firma: str) -> bool:
        if exp != 0 and exp < int(time.time()):
            return False
        return hmac.compare_digest(self.firma_url(accion, id, exp), firma)

    # ------------------------------------------------------------------
    # App -> ONLYOFFICE
    # ------------------------------------------------------------------
    async def comando(self, orden: dict[str, Any]) -> dict[str, Any]:
        """Envía orden al Command Service (forcesave, drop, etc)."""
        cuerpo = dict(orden)
        cuerpo["token"] = self.firmar({**orden, "operation": "command"})

        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + self.firmar({"payload": orden, "operation": "command"}),
        }

        r = await self._http.post(f"{self.internal_url}/command", json=cuerpo, headers=headers)
        r.raise_for_status()
        data = r.json()
        if not isinstance(data, dict) or "error" not in data:
            raise OnlyOfficeError(f"Respuesta inesperada de ONLYOFFICE: {r.text[:200]}")
        return data

    async def convertir(self, ruta: str, tipo_entrada: str, tipo_salida: str) -> bytes:
        """Convierte un archivo con /converter/from-file (desde v10)."""
        parametros = {
            "filetype": tipo_entrada,
            "outputtype": tipo_salida,
            "title": f"documento.{tipo_salida}",
            "operation": "converter",
        }
        with open(ruta, "rb") as f:
            files = {"file": (f"documento.{tipo_entrada}", f, "application/octet-stream")}
            data = {"token": self.firmar(parametros)}
            r = await self._http.post(
                f"{self.internal_url}/converter/from-file",
                files=files,
                data=data,
                headers={"Accept": "application/json"},
            )
        r.raise_for_status()
        # Si no puede convertir responde 200 con {"error": código}
        if r.content.startswith(b'{"error"'):
            raise OnlyOfficeError(f"ONLYOFFICE no pudo convertir: {r.text[:200]}")
        return r.content

    async def descargar_archivo(self, url: str) -> bytes:
        """Descarga el archivo guardado; reescribe la URL para pasar por la red interna."""
        parsed = urlparse(url)
        if not parsed.path:
            raise OnlyOfficeError("ONLYOFFICE envió una URL de archivo no válida.")
        interna = self.internal_url + parsed.path
        if parsed.query:
            interna += "?" + parsed.query

        r = await self._http.get(interna)
        r.raise_for_status()
        bytes_ = r.content
        if not bytes_.startswith(b"PK\x03\x04"):
            raise OnlyOfficeError("El archivo recibido de ONLYOFFICE no es un .docx (magic bytes).")
        return bytes_

    async def disponible(self) -> bool:
        try:
            r = await self._http.get(f"{self.internal_url}/healthcheck")
            return r.text.strip() == "true"
        except httpx.HTTPError:
            return False


# ------------------------------------------------------------------
# Singleton y dependencia FastAPI
# ------------------------------------------------------------------
_client: OnlyOfficeClient | None = None


def init_client() -> OnlyOfficeClient:
    global _client
    _client = OnlyOfficeClient(
        public_url=settings.ONLYOFFICE_PUBLIC_URL,
        internal_url=settings.ONLYOFFICE_INTERNAL_URL,
        app_internal_url=settings.APP_INTERNAL_URL,
        jwt_secret=settings.ONLYOFFICE_JWT_SECRET,
    )
    return _client


def get_client() -> OnlyOfficeClient:
    if _client is None:
        raise RuntimeError("OnlyOfficeClient no inicializado. Llamar init_client() en lifespan.")
    return _client


async def close_client() -> None:
    if _client is not None:
        await _client.aclose()
