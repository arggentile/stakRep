"""Settings de la app, cargadas desde .env o variables de entorno."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+psycopg://dev:dev@localhost:5432/blog"
    JWT_SECRET: str = "dev-secret"
    JWT_EXPIRE_HOURS: int = 24
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 10
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # ONLYOFFICE
    ONLYOFFICE_PUBLIC_URL: str = "http://localhost:8081"
    ONLYOFFICE_INTERNAL_URL: str = "http://onlyoffice"
    APP_INTERNAL_URL: str = "http://backend:8000"
    ONLYOFFICE_JWT_SECRET: str = "cambiame-32-caracteres-minimo-xxxxxxxx"
    APP_ORGANISMO: str = "Organismo de Ejemplo"
    ESCRITOS_DIR: str = "./storage/escritos"

    # PUMA (API externa de expedientes judiciales). Vacías = servicio deshabilitado.
    PUMA_BASE_URL: str = ""  # debe ser https://
    PUMA_API_KEY: str = ""
    PUMA_RUN_MODE: str = "local"  # local | dev -> servicios "test-"; prod -> "prod-"
    # URL completa del listado de organismos (secretarías) de PUMA. Vacía = búsqueda deshabilitada.
    PUMA_ORGANISMOS_URL: str = (
        ""  # p. ej. https://persona-viedma-test.jusrionegro.gov.ar/principal/api/v1/organismos
    )
    PUMA_TIMEOUT: float = 20.0
    PUMA_CA_BUNDLE: str = ""  # ruta a un .pem si PUMA usa una CA interna

    # Firma digital de PDF con firmador externo (port de syncfirma, ver firma.md).
    # Secreto de los JWT de sesión de firma. Vacío = se deriva de JWT_SECRET (HMAC), así un
    # token de login nunca sirve como token de firma ni al revés.
    FIRMA_JWT_SECRET: str = ""
    FIRMA_JWT_LEEWAY: int = 0  # segundos de tolerancia de reloj al validar exp/iat
    FIRMA_CARPETA_HORAS: int = 24  # vigencia de la carpeta y de su token
    FIRMA_MAX_MB: int = 20  # tamaño máximo de cada PDF firmado que sube el firmador
    # Rate limit del API del firmador, por IP: N pedidos por ventana de M segundos.
    FIRMA_LIMITE_PEDIDOS: int = 10
    FIRMA_LIMITE_VENTANA_SEG: int = 60
    # URL del backend tal como la ve el firmador (se le pasa al lanzarlo).
    FIRMA_API_URL: str = "http://localhost:8000"
    # Plantilla del link que abre el firmador (protocolo propio). Vacía = el front muestra los
    # datos para copiarlos. Marcadores: {api}, {carpeta_id}, {token} (van url-encodeados).
    FIRMA_CLIENTE_URL: str = ""
    # Archivo .cp-sign v3 para "PJRN Firma Digital": el token va firmado RS256 con esta clave
    # privada (PEM) y el firmador lo valida con la pública que trae adentro, buscada por `kid`.
    # Vacía = tokens HS256 sin archivo (el firmador PJRN no los acepta).
    FIRMA_RSA_CLAVE_PRIVADA: str = ""  # ruta al .pem, p. ej. ./secrets/prod-2026-03-private.pem
    FIRMA_RSA_KID: str = "prod-2026-03"  # tiene que estar en jwt.trusted.key.ids del firmador
    FIRMA_RSA_EMISOR: str = "firma-backend-prod"  # tiene que estar en jwt.trusted.issuers
    FIRMA_ARCHIVO_EXTENSION: str = ".cp-sign"  # variante del firmador (.cp-sign = penal)
    # Rechazar PDFs subidos que no traen ninguna firma (/ByteRange).
    FIRMA_EXIGIR_FIRMA_PDF: bool = True

    # Auditoría: un AuditEntry por request con alguno de estos métodos.
    AUDIT_REQUESTS: bool = True
    AUDIT_METODOS: list[str] = ["POST", "PUT", "PATCH", "DELETE"]
    # Trail de cambios de modelos (audittrail) y acciones de negocio (auditlog).
    AUDIT_CAMBIOS: bool = True
    # Llamados a servicios externos (auditcurl) con request y respuesta. Un request que hizo
    # llamados graba su AuditEntry aunque sea GET. Los bodies de más se truncan (en caracteres).
    AUDIT_LLAMADAS: bool = True
    AUDIT_LLAMADAS_MAX_BODY: int = 65536

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
