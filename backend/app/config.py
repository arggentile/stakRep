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

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
