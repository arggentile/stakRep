"""Settings de la app, cargadas desde .env o variables de entorno."""

# BaseSettings: clase base especializada en leer configuración desde el entorno/.env.
# SettingsConfigDict: diccionario de opciones de comportamiento para BaseSettings.
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # ---------- 1. Base de Datos, Auth y Almacenamiento Base ----------
    # Cadena de conexión SQLAlchemy usando el driver psycopg (v3) para PostgreSQL
    DATABASE_URL: str = "postgresql+psycopg://dev:dev@localhost:5432/blog"
    # Clave secreta para firmar y verificar los tokens JWT de sesión de usuarios (cambiar en producción)
    JWT_SECRET: str = "dev-secret"
    # Tiempo de vida del token de login en horas
    JWT_EXPIRE_HOURS: int = 24
    # Carpeta local donde se guardan los archivos adjuntos (Attachment)
    UPLOAD_DIR: str = "./uploads"
    # Límite máximo en megabytes permitido por archivo subido
    MAX_UPLOAD_MB: int = 10
    # Lista de orígenes (URLs del frontend) autorizados por CORS
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    # ---------- 2. Integración con ONLYOFFICE Document Server ----------
    # URL desde la cual el navegador del usuario descarga el script JS del editor
    ONLYOFFICE_PUBLIC_URL: str = "http://localhost:8081"
    # URL interna (red Docker) que usa este backend para comunicarse con ONLYOFFICE
    ONLYOFFICE_INTERNAL_URL: str = "http://onlyoffice"
    # URL interna que ONLYOFFICE usa para enviar callbacks/webhooks al guardar el documento
    APP_INTERNAL_URL: str = "http://backend:8000"
    # Secreto compartido para firmar los payloads JWT entre el backend y ONLYOFFICE
    ONLYOFFICE_JWT_SECRET: str = "cambiame-32-caracteres-minimo-xxxxxxxx"
    # Nombre institucional que se inyecta en encabezados o plantillas de escritos
    APP_ORGANISMO: str = "Organismo de Ejemplo"
    # Directorio donde se almacenan los archivos .docx y sus versiones PDF firmadas
    ESCRITOS_DIR: str = "./storage/escritos"

    # ---------- 3. Integración con PUMA (Sistema Judicial Externo) ----------
    # URL base de la API de PUMA; si queda vacía (""), el módulo PUMA se deshabilita
    PUMA_BASE_URL: str = ""
    # Credencial de autenticación (header/query apikey) para consumir PUMA
    PUMA_API_KEY: str = ""
    # Entorno de ejecución ("local" | "dev" apuntan a servicios de test; "prod" a producción)
    PUMA_RUN_MODE: str = "local"
    # Endpoint específico para autocompletar/listar organismos y secretarías judiciales
    PUMA_ORGANISMOS_URL: str = ""
    # Endpoint de búsqueda de empleados (personas de PUMA) para elegir firmantes
    PUMA_EMPLEADOS_URL: str = ""
    # Tiempo máximo de espera (en segundos) antes de abortar una petición HTTP a PUMA
    PUMA_TIMEOUT: float = 20.0
    # Ruta a un archivo de certificado .pem interno si PUMA usa una Autoridad Certificadora propia
    PUMA_CA_BUNDLE: str = ""

    # ---------- 4. Firma Digital de PDF (Firmador de Escritorio) ----------
    # Secreto HMAC para tokens de carpeta de firma (si está vacío, se deriva de JWT_SECRET)
    FIRMA_JWT_SECRET: str = ""
    # Margen de tolerancia en segundos ante diferencias de reloj entre el servidor y la PC del usuario
    FIRMA_JWT_LEEWAY: int = 0
    # Horas de validez de una CarpetaFirma antes de pasar a estado "expirada"
    FIRMA_CARPETA_HORAS: int = 24
    # Peso máximo en MB permitido para cada PDF firmado que devuelve el firmador
    FIRMA_MAX_MB: int = 20
    # Rate limiting del API de firma: máximo 10 peticiones por IP cada 60 segundos
    FIRMA_LIMITE_PEDIDOS: int = 10
    FIRMA_LIMITE_VENTANA_SEG: int = 60
    # URL pública del backend que se incrusta en el paquete para que el firmador sepa dónde conectarse
    FIRMA_API_URL: str = "http://localhost:8000"
    # Esquema de URL personalizada (deep link) para abrir la app firmadora desde el navegador
    FIRMA_CLIENTE_URL: str = ""
    # Ruta a la clave privada RSA (.pem) para firmar tokens RS256 exigidos por PJRN Firma Digital
    FIRMA_RSA_CLAVE_PRIVADA: str = ""
    # Identificador de clave (Key ID) que debe coincidir con la clave pública configurada en el firmador
    FIRMA_RSA_KID: str = "prod-2026-03"
    # Nombre del emisor (claim `iss` del JWT) aceptado por el firmador
    FIRMA_RSA_EMISOR: str = "firma-backend-prod"
    # Extensión del archivo descargable que lanza el firmador local (ej. ".cp-sign")
    FIRMA_ARCHIVO_EXTENSION: str = ".cp-sign"
    # Si es True, inspecciona los bytes del PDF subido buscando `/ByteRange` para asegurar que tenga firma
    FIRMA_EXIGIR_FIRMA_PDF: bool = True

    # ---------- 5. Sistema de Auditoría ----------
    # Activa/desactiva el registro general de requests HTTP en `AuditEntry`
    AUDIT_REQUESTS: bool = True
    # Métodos HTTP que disparan grabación automática en `AuditEntry`
    AUDIT_METODOS: list[str] = ["POST", "PUT", "PATCH", "DELETE"]
    # Activa/desactiva el seguimiento de cambios en tablas (`AuditTrail`) y eventos (`AuditLog`)
    AUDIT_CAMBIOS: bool = True
    # Activa/desactiva el guardado de requests/responses salientes a PUMA/ONLYOFFICE (`AuditCurl`)
    AUDIT_LLAMADAS: bool = True
    # Límite máximo de caracteres a guardar en `AuditCurl.response_body` para no saturar PostgreSQL
    AUDIT_LLAMADAS_MAX_BODY: int = 65536

    # Configuración del comportamiento de lectura de Pydantic Settings:
    # - env_file=".env": lee automáticamente el archivo .env en la raíz del proyecto
    # - extra="ignore": si en el .env hay variables que no están declaradas en esta clase, las ignora sin dar error
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


# Instancia singleton: se evalúa una vez al importar el módulo y se reutiliza en toda la aplicación
settings = Settings()
