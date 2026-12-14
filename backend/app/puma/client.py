"""Cliente asíncrono para la API de expedientes judiciales de PUMA.

Port de `PumaApiService` (PHP/Yii). Diferencias deliberadas con el original:
  - Los errores se levantan como excepciones (`PumaError` y subclases) en lugar de
    devolver dicts {success, error, data, message}; el router las traduce a HTTP.
  - La apikey nunca se loguea (el PHP logueaba la URL completa).
  - Los parámetros se codifican con httpx (el PHP los concatenaba sin escapar).
"""

from __future__ import annotations

import logging
import re
import ssl
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx

from app.audit.http import ClienteAuditado
from app.config import settings

logger = logging.getLogger(__name__)

_APIKEY_RE = re.compile(r"(apikey=)[^&\s\"']+", re.I)


class _OcultarApiKey(logging.Filter):
    """httpx loguea en INFO la URL completa de cada request ("HTTP Request: GET ...");
    con PUMA eso incluye la apikey en la query. La reemplazamos por ***."""

    def filter(self, record: logging.LogRecord) -> bool:
        mensaje = record.getMessage()
        if "apikey=" in mensaje.lower():
            record.msg = url_sin_apikey(mensaje)
            record.args = ()
        return True


logging.getLogger("httpx").addFilter(_OcultarApiKey())

# Misma regla que el PHP (RFC 4122, versiones 1 a 5).
_UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", re.I
)

# Identifica a este sistema ante PUMA (`origen_aplicacion` en envíos y consultas).
ORIGEN_APLICACION = "CHOIQUE"
# Rol con el que este sistema presenta escritos (`rol_origen`): siempre defensor.
ROL_ORIGEN = "DEFENSOR"

# run_mode de la app -> prefijo de los servicios en el gateway de PUMA.
_PREFIJOS = {"local": "test", "dev": "test", "prod": "prod"}


class PumaError(RuntimeError):
    """Base de todos los errores del cliente PUMA.

    `url` es la URL consultada con la apikey enmascarada (None si el error ocurrió antes
    de armar la consulta: validación o configuración). Si PUMA llegó a responder,
    `status_code` y `respuesta` (el body: JSON parseado o texto) quedan disponibles.
    """

    url: str | None = None
    status_code: int | None = None
    respuesta: Any = None

    @property
    def mensaje_puma(self) -> str | None:
        """Mensaje de error que mandó PUMA en el body (`data.message` o `message`).

        Port de `handleGuzzleExceptionEnvioSimple`: el ingreso simple responde los errores
        como `{success: false, data: {message: ...}}`.
        """
        r = self.respuesta
        if not isinstance(r, dict):
            return None
        data = r.get("data")
        for fuente in (data if isinstance(data, dict) else {}, r):
            mensaje = fuente.get("message")
            if isinstance(mensaje, str) and mensaje.strip():
                return mensaje.strip()
        return None


class PumaConfigError(PumaError):
    """Faltan PUMA_BASE_URL o PUMA_API_KEY."""


class PumaValidacionError(PumaError):
    """Parámetros inválidos detectados antes de llamar a la API."""


class PumaClienteError(PumaError):
    """La API respondió 4xx."""

    def __init__(self, status_code: int, mensaje: str) -> None:
        super().__init__(mensaje)
        self.status_code = status_code


class PumaServidorError(PumaError):
    """La API respondió 5xx, no respondió a tiempo, falló la red o devolvió algo no-JSON."""


@dataclass(frozen=True)
class PumaRespuesta:
    datos: Any
    url: str  # URL consultada, con la apikey enmascarada
    status_code: int = 200


def url_sin_apikey(url: httpx.URL | str) -> str:
    return _APIKEY_RE.sub(r"\1***", str(url))


def _uuid_valido(valor: UUID | str | None) -> bool:
    return valor is not None and bool(_UUID_RE.match(str(valor)))


class PumaClient:
    """Instanciar una sola vez en el lifespan de FastAPI."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        run_mode: str = "local",
        organismos_url: str = "",
        empleados_url: str = "",
        timeout: float = 20.0,
        ca_bundle: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        base_url = base_url.strip().rstrip("/")
        if base_url and not base_url.lower().startswith("https://"):
            raise ValueError("PUMA_BASE_URL debe usar https://")
        organismos_url = organismos_url.strip().rstrip("/")
        if organismos_url and not organismos_url.lower().startswith("https://"):
            raise ValueError("PUMA_ORGANISMOS_URL debe usar https://")
        empleados_url = empleados_url.strip().rstrip("/")
        if empleados_url and not empleados_url.lower().startswith("https://"):
            raise ValueError("PUMA_EMPLEADOS_URL debe usar https://")
        if run_mode not in _PREFIJOS:
            raise ValueError(f"PUMA_RUN_MODE inválido: {run_mode!r} (local, dev o prod)")

        self.base_url = base_url
        self._api_key = api_key
        self.prefijo = _PREFIJOS[run_mode]
        # Organismos (secretarías, juzgados...) viven en otro servicio de PUMA ("principal"),
        # fuera del gateway de expedientes: la URL completa se configura aparte.
        self.organismos_url = organismos_url
        # Empleados (personas que firman) viven en el servicio "persona": URL completa aparte.
        self.empleados_url = empleados_url

        # Verificación TLS siempre activa; ca_bundle solo agrega una CA propia.
        verify: ssl.SSLContext | bool = (
            ssl.create_default_context(cafile=ca_bundle) if ca_bundle else True
        )
        self._http = ClienteAuditado(
            servicio="puma",
            timeout=timeout,
            verify=verify,
            follow_redirects=False,
            headers={"Accept": "application/json"},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------
    # Métodos públicos (uno por método del PHP)
    # ------------------------------------------------------------------
    async def detalle_expediente(
        self, id_expediente: str, id_persona: UUID | str, expand: str | None = None
    ) -> PumaRespuesta:
        """`expand` admite p. ej. "intervinientes,computo_pena"."""
        self._validar_persona(id_persona)
        self._validar_expediente(id_expediente)
        return await self._get(
            "detalle-expediente",
            "detalle-expediente",
            {"id_persona": id_persona, "id_expediente": id_expediente, "expand": expand},
        )

    async def movimientos_expediente(
        self, id_expediente: str, id_persona: UUID | str, expand: str | None = None
    ) -> PumaRespuesta:
        self._validar_persona(id_persona)
        self._validar_expediente(id_expediente)
        return await self._get(
            "expediente",
            "expediente",
            {"id_persona": id_persona, "id_expediente": id_expediente, "expand": expand},
        )

    async def archivo_movimiento(
        self,
        id_expediente_movimiento: str,
        id_persona: UUID | str,
        id_archivo: str,
        es_archivo_principal: bool,
        id_notificacion: str | None = None,
        expand: str | None = None,
    ) -> PumaRespuesta:
        self._validar_persona(id_persona)
        return await self._get(
            "movimiento-archivo",
            "movimiento-archivo",
            {
                "id_persona": id_persona,
                "id_expediente_movimiento": id_expediente_movimiento,
                "id_archivo": id_archivo,
                # Como el PHP: siempre se manda, vacío si no hay notificación.
                "id_notificacion": id_notificacion or "",
                "es_archivo_principal": "1" if es_archivo_principal else "0",
                "expand": expand,
            },
        )

    async def mis_expedientes(
        self,
        id_persona: UUID | str,
        caratula: str | None = None,
        page: int | None = None,
        expand: str | None = None,
    ) -> PumaRespuesta:
        self._validar_persona(id_persona)
        return await self._get(
            "mis-expedientes",
            "mis-expedientes",
            {"id_persona": id_persona, "page": page, "caratula": caratula, "expand": expand},
        )

    async def organismos(
        self, descripcion: str | None = None, page: int | None = None
    ) -> PumaRespuesta:
        """Busca organismos (p. ej. secretarías) por `descripcion`. No depende de la persona.

        Responde `{success, data: {items: [{id_organismo, descripcion, ...}], links, paginado}}`.
        """
        if not self.organismos_url:
            raise PumaConfigError("La búsqueda de organismos de PUMA no está configurada")
        descripcion = (descripcion or "").strip() or None
        return await self._get_url(
            self.organismos_url, {"descripcion": descripcion, "page": page}, "organismos"
        )

    async def empleados(
        self,
        apellido_nombre: str | None = None,
        numero: str | None = None,
        page: int | None = None,
    ) -> PumaRespuesta:
        """Busca empleados (personas de PUMA) por apellido y nombre o por número.

        Se usa para elegir los firmantes del envío simple. No depende de la persona.
        """
        if not self.empleados_url:
            raise PumaConfigError("La búsqueda de empleados de PUMA no está configurada")
        apellido_nombre = (apellido_nombre or "").strip() or None
        numero = (numero or "").strip() or None
        if apellido_nombre is None and numero is None:
            raise PumaValidacionError("Indicá apellido y nombre o número")
        return await self._get_url(
            self.empleados_url,
            {"apellido_nombre": apellido_nombre, "numero": numero, "page": page},
            "empleados",
        )

    async def organismos_habilitados(
        self, id_expediente: str, expand: str | None = None
    ) -> PumaRespuesta:
        """Organismos ante los que se puede presentar un escrito en el expediente.

        Port de `organismosHabilitados`. Responde `{success, data: [{id_organismo,
        descripcion}]}` (lista completa, sin paginar). No depende de la persona.
        """
        self._validar_expediente(id_expediente)
        return await self._get(
            "organismos-habilitados",
            "organismos-habilitados",
            {
                "id_expediente": id_expediente,
                "origen_aplicacion": ORIGEN_APLICACION,
                "expand": expand,
            },
            recurso="expediente-movimiento",
        )

    async def tipos_movimientos_by_organismo(
        self,
        id_expediente: str,
        id_organismo: str,
        id_persona: UUID | str,
        expand: str | None = None,
    ) -> PumaRespuesta:
        """Tipos de movimiento (escrito) que se pueden presentar ante el organismo.

        Port de `tiposMovimientosByOrganismo`. `id_persona` va como `id_persona_creacion`;
        `rol_origen` es siempre `ROL_ORIGEN`.
        """
        self._validar_persona(id_persona)
        self._validar_expediente(id_expediente)
        if not id_organismo.strip():
            raise PumaValidacionError("id_organismo nulo")
        return await self._get(
            "tipos-movimiento",
            "tipos-movimientos-by-organismo",
            {
                "id_expediente": id_expediente,
                "id_organismo": id_organismo.strip(),
                "rol_origen": ROL_ORIGEN,
                "id_persona_creacion": id_persona,
                "origen_aplicacion": ORIGEN_APLICACION,
                "expand": expand,
            },
            recurso="expediente-movimiento",
        )

    async def ingreso_simple(
        self, data: dict[str, Any], expand: str | None = None
    ) -> PumaRespuesta:
        """Envío simple: POST JSON a `expediente-movimiento/ingreso-simple`.

        Port de `enviarIngresoSimple`. El body lo arma `app.puma.envios`; acá solo se manda.
        """
        if not self.base_url:
            raise PumaConfigError("El servicio PUMA no está configurado")
        return await self._request(
            "POST",
            self.url("ingreso-simple", "ingreso-simple", recurso="expediente-movimiento"),
            {"expand": expand},
            "ingreso-simple",
            json=data,
        )

    # ------------------------------------------------------------------
    # Internos
    # ------------------------------------------------------------------
    @staticmethod
    def _validar_persona(id_persona: UUID | str | None) -> None:
        if not _uuid_valido(id_persona):
            raise PumaValidacionError("id_persona inválido")

    @staticmethod
    def _validar_expediente(id_expediente: str | None) -> None:
        if not id_expediente or not str(id_expediente).strip():
            raise PumaValidacionError("id_expediente nulo")

    def url(self, servicio: str, ruta: str, recurso: str = "expediente") -> str:
        return (
            f"{self.base_url}/{self.prefijo}-expjud-choique-{servicio}"
            f"/expjud/api/v1/{recurso}/{ruta}"
        )

    async def _get(
        self, servicio: str, ruta: str, params: dict[str, Any], recurso: str = "expediente"
    ) -> PumaRespuesta:
        if not self.base_url:
            raise PumaConfigError("El servicio PUMA no está configurado")
        return await self._get_url(self.url(servicio, ruta, recurso), params, ruta)

    async def _get_url(self, base: str, params: dict[str, Any], ruta: str) -> PumaRespuesta:
        """GET a `base` con `params` + apikey. `ruta` solo identifica el llamado en los logs."""
        return await self._request("GET", base, params, ruta)

    async def _request(
        self,
        method: str,
        base: str,
        params: dict[str, Any],
        ruta: str,
        json: Any = None,
    ) -> PumaRespuesta:
        if not self._api_key:
            raise PumaConfigError("El servicio PUMA no está configurado")

        # None = parámetro opcional ausente: no se manda (igual que el PHP).
        query = {k: str(v) for k, v in params.items() if v is not None}
        query["apikey"] = self._api_key
        url = httpx.URL(base, params=query)
        visible = url_sin_apikey(url)
        logger.info("PUMA %s %s", method, visible)

        def error(exc: PumaError, r: httpx.Response | None = None) -> PumaError:
            exc.url = visible
            if r is not None:
                exc.status_code = r.status_code
                try:
                    exc.respuesta = r.json()
                except ValueError:
                    exc.respuesta = r.text[:2000] or None
            return exc

        try:
            r = await self._http.request(method, url, json=json)
        except httpx.TimeoutException as e:
            logger.warning("PUMA timeout en %s", ruta)
            raise error(PumaServidorError("PUMA no respondió a tiempo")) from e
        except httpx.HTTPError as e:
            logger.warning("PUMA error de red en %s: %s", ruta, type(e).__name__)
            raise error(PumaServidorError("No se pudo conectar con PUMA")) from e

        if r.status_code >= 500:
            logger.warning("PUMA %s respondió %s", ruta, r.status_code)
            raise error(PumaServidorError(f"PUMA respondió {r.status_code}"), r)
        if r.status_code >= 400:
            logger.info("PUMA %s respondió %s", ruta, r.status_code)
            raise error(PumaClienteError(r.status_code, f"PUMA respondió {r.status_code}"), r)

        try:
            return PumaRespuesta(datos=r.json(), url=visible, status_code=r.status_code)
        except ValueError as e:
            raise error(PumaServidorError("PUMA devolvió una respuesta que no es JSON"), r) from e


# ----------------------------------------------------------------------
# Singleton para FastAPI
# ----------------------------------------------------------------------
_client: PumaClient | None = None


def init_puma_client() -> PumaClient:
    global _client
    _client = PumaClient(
        base_url=settings.PUMA_BASE_URL,
        api_key=settings.PUMA_API_KEY,
        run_mode=settings.PUMA_RUN_MODE,
        organismos_url=settings.PUMA_ORGANISMOS_URL,
        empleados_url=settings.PUMA_EMPLEADOS_URL,
        timeout=settings.PUMA_TIMEOUT,
        ca_bundle=settings.PUMA_CA_BUNDLE or None,
    )
    return _client


def get_puma_client() -> PumaClient:
    if _client is None:
        raise RuntimeError("PumaClient no inicializado. Llamar init_puma_client() en lifespan.")
    return _client


async def close_puma_client() -> None:
    if _client is not None:
        await _client.aclose()
