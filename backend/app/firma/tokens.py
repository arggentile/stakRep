"""JWT de las sesiones de firma. Port de syncfirma `services/JwtService.php` y
`components/JwtIdentity.php`.

El token se emite al crear la carpeta (o al reemitirlo) y es lo único que recibe el firmador
externo: con él opera `/sync-firma/*` sin la sesión del usuario. Claims:

  sub         id del usuario dueño de la carpeta
  carpeta_id  UUID de la carpeta
  jti         id único del token (queda en la carpeta para auditoría)
  iat / exp   emisión y vencimiento (exp = vencimiento de la carpeta)
  iss         FIRMA_API_URL
  aud         "syncfirma": un JWT de otro uso, aunque compartiera secreto, no pasa

Modo RS256 (`FIRMA_RSA_CLAVE_PRIVADA` configurada): es el formato que espera "PJRN Firma
Digital" 1.2+. El token viaja dentro de un archivo `.cp-sign` v3 (`{"version": 3,
"request_token": <jwt>}`) que el navegador baja y el sistema operativo abre con el firmador.
El firmador valida la firma con la clave pública que trae embebida (por `kid`), el `iss` contra
`jwt.trusted.issuers` y `aud == "firmadigital-desktop"`; después usa el mismo token como
`Authorization: Bearer` contra `{api_base_url}/recuperar-a-firmar` etc. Claims:

  uuid          UUID de la carpeta (en HS256 es `carpeta_id`)
  sub, jti, iat, exp
  user_display  nombre que muestra el firmador
  iss           FIRMA_RSA_EMISOR
  aud           "firmadigital-desktop"
  api_base_url  FIRMA_API_URL + "/sync-firma"

Diferencias con el original (a propósito):
  - No hay modo "test" que acepte tokens sin firma (`allow_unsigned_jwt`).
  - No se aceptan los tokens estáticos (los Yii los deprecaba con fecha de corte).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from jose import ExpiredSignatureError, JWTError, jwt

from app.config import settings
from app.models import utcnow

ALGORITMO = "HS256"
AUDIENCIA = "syncfirma"
ALGORITMO_RSA = "RS256"
AUDIENCIA_FIRMADOR = "firmadigital-desktop"  # fija en el firmador PJRN
VERSION_ARCHIVO = 3


class TokenFirmaError(Exception):
    """Token de firma inválido; `detalle` va tal cual al cliente."""

    def __init__(self, detalle: str) -> None:
        super().__init__(detalle)
        self.detalle = detalle


def _secreto() -> str:
    if settings.FIRMA_JWT_SECRET:
        return settings.FIRMA_JWT_SECRET
    # Clave derivada: separa los tokens de firma de los de login aunque haya un solo secreto.
    return hmac.new(settings.JWT_SECRET.encode(), b"syncfirma-v1", hashlib.sha256).hexdigest()


def modo_rsa() -> bool:
    """True si se emiten tokens RS256 en archivo `.cp-sign` (firmador PJRN)."""
    return bool(settings.FIRMA_RSA_CLAVE_PRIVADA)


@lru_cache(maxsize=4)
def _claves_rsa(ruta: str) -> tuple[str, str]:
    """(privada PEM, pública PEM) leídas del archivo. Cacheadas por ruta."""
    try:
        datos = Path(ruta).read_bytes()
        privada = serialization.load_pem_private_key(datos, password=None)
    except (OSError, ValueError, TypeError) as e:
        raise RuntimeError(f"No se pudo leer la clave de firma FIRMA_RSA_CLAVE_PRIVADA: {e}") from e
    publica = privada.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return datos.decode(), publica.decode()


def api_base_url() -> str:
    """URL base que el firmador usa para `/recuperar-a-firmar`, etc."""
    return settings.FIRMA_API_URL.rstrip("/") + "/sync-firma"


def archivo_firma(token: str) -> str:
    """Contenido del `.cp-sign` v3 que abre el firmador."""
    return json.dumps({"version": VERSION_ARCHIVO, "request_token": token})


def nombre_archivo(carpeta_id: uuid.UUID | str) -> str:
    return f"firma-{carpeta_id}{settings.FIRMA_ARCHIVO_EXTENSION}"


def hash_token(token: str) -> str:
    """SHA-256 hex del token, lo que se guarda en la carpeta (nunca el token)."""
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class TokenEmitido:
    token: str
    jti: str
    hash: str


def emitir(
    user_id: int, carpeta_id: uuid.UUID, vence: datetime, user_display: str = ""
) -> TokenEmitido:
    """Crea el JWT de una carpeta. Equivale a `JwtService::createToken` (HS256) o al
    `request_token` del `.cp-sign` v3 (RS256), según `modo_rsa()`."""
    ahora = int(utcnow().timestamp())
    exp = int(vence.timestamp())
    if exp <= ahora:
        raise ValueError("El vencimiento del token tiene que ser posterior a su emisión.")
    if modo_rsa():
        jti = str(uuid.uuid4())
        privada, _ = _claves_rsa(settings.FIRMA_RSA_CLAVE_PRIVADA)
        claims_rsa = {
            "uuid": str(carpeta_id),
            "sub": str(user_id),
            "jti": jti,
            "iat": ahora,
            "exp": exp,
            "user_display": user_display,
            "iss": settings.FIRMA_RSA_EMISOR,
            "aud": AUDIENCIA_FIRMADOR,
            "api_base_url": api_base_url(),
        }
        token = jwt.encode(
            claims_rsa,
            privada,
            algorithm=ALGORITMO_RSA,
            headers={"kid": settings.FIRMA_RSA_KID},
        )
        return TokenEmitido(token=token, jti=jti, hash=hash_token(token))
    jti = secrets.token_hex(16)
    claims = {
        "sub": str(user_id),
        "carpeta_id": str(carpeta_id),
        "jti": jti,
        "iat": ahora,
        "exp": exp,
        "iss": settings.FIRMA_API_URL,
        "aud": AUDIENCIA,
    }
    token = jwt.encode(claims, _secreto(), algorithm=ALGORITMO)
    return TokenEmitido(token=token, jti=jti, hash=hash_token(token))


@dataclass
class IdentidadFirma:
    """Quién llama al API del firmador (equivale a `JwtIdentity`)."""

    user_id: int
    carpeta_id: str | None
    jti: str | None
    token: str
    claims: dict[str, Any]


def validar(token: str) -> IdentidadFirma:
    """Verifica firma, vencimiento y audiencia. Equivale a `JwtService::validateToken` +
    `JwtIdentity::findIdentityByAccessToken`.

    El algoritmo sale del header, pero cada rama verifica con su propia clave y solo acepta su
    algoritmo: un RS256 nunca se valida con el secreto HMAC ni al revés."""
    try:
        alg = jwt.get_unverified_header(token).get("alg")
    except JWTError as e:
        raise TokenFirmaError("Token de firma inválido.") from e
    try:
        if alg == ALGORITMO_RSA and modo_rsa():
            _, publica = _claves_rsa(settings.FIRMA_RSA_CLAVE_PRIVADA)
            claims = jwt.decode(
                token,
                publica,
                algorithms=[ALGORITMO_RSA],
                audience=AUDIENCIA_FIRMADOR,
                issuer=settings.FIRMA_RSA_EMISOR,
                options={"leeway": settings.FIRMA_JWT_LEEWAY},
            )
            claims["carpeta_id"] = claims.get("uuid")
            if not claims["carpeta_id"]:
                raise TokenFirmaError("Token de firma inválido.")
        else:
            claims = jwt.decode(
                token,
                _secreto(),
                algorithms=[ALGORITMO],
                audience=AUDIENCIA,
                options={"leeway": settings.FIRMA_JWT_LEEWAY},
            )
    except ExpiredSignatureError as e:
        raise TokenFirmaError("El token de firma venció.") from e
    except JWTError as e:
        raise TokenFirmaError("Token de firma inválido.") from e
    try:
        user_id = int(claims["sub"])
    except (KeyError, ValueError) as e:
        raise TokenFirmaError("Token de firma inválido.") from e
    return IdentidadFirma(
        user_id=user_id,
        carpeta_id=claims.get("carpeta_id"),
        jti=claims.get("jti"),
        token=token,
        claims=claims,
    )
