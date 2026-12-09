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
    PUMA_TIMEOUT: float = 20.0
    PUMA_CA_BUNDLE: str = ""  # ruta a un .pem si PUMA usa una CA interna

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
