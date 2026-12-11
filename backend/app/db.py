"""Engine y sesión de SQLModel."""

# Generator[TipoYield, TipoSend, TipoReturn]: anotación de tipo para funciones que usan `yield`
from collections.abc import Generator

# Session: representa una conversación/transacción con la base de datos.
# create_engine: crea la fábrica de conexiones hacia PostgreSQL.
from sqlmodel import Session, create_engine

# Importa la configuración cargada desde el archivo .env
from app.config import settings

# Crea el motor global (Engine) de SQLAlchemy/SQLModel una sola vez al importar el módulo:
# - settings.DATABASE_URL: cadena de conexión (ej. "postgresql+psycopg://dev:dev@localhost:5432/blog")
# - echo=False: no imprime todas las consultas SQL crudas en la consola (poner True solo para depurar)
# - pool_pre_ping=True: antes de entregar una conexión del pool, envía un "SELECT 1" rápido para
#   verificar que PostgreSQL no la haya cerrado por inactividad; si murió, la reconecta automáticamente.
engine = create_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)


def get_session() -> Generator[Session, None, None]:
    """
    Dependencia para los endpoints de FastAPI (`session: Session = Depends(get_session)`).
    Implementa el patrón 'Una sesión por petición HTTP':
    1. Abre una sesión nueva tomando una conexión libre del pool.
    2. Entrega (`yield`) esa sesión al endpoint para que haga sus consultas o commits.
    3. Al salir del bloque `with` (cuando el endpoint termina o lanza una excepción),
       cierra la sesión automáticamente y devuelve la conexión al pool para que otro request la reuse.
    """
    with Session(engine) as session:
        yield session
