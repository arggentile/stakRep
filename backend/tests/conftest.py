"""Fixtures compartidas (requieren DB levantada)."""

import uuid
from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.config import settings
from app.db import engine
from app.main import app
from app.models import AuditCurl, AuditEntry, AuditLog, AuditTrail
from app.puma.client import PumaClient, get_puma_client
from tests.limpieza import Registro
from tests.puma_utils import Handler


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "audit: deja activa la auditoría (requests, trail y log)")


@pytest.fixture(scope="session", autouse=True)
def _limpiar_db() -> Iterator[None]:
    """Los tests usan la DB de desarrollo: al terminar la corrida borra todo lo que crearon
    (usuarios, expedientes, escritos y sus archivos, movimientos...)."""
    with Registro() as registro:
        yield
    registro.limpiar()


@pytest.fixture(autouse=True)
def _sin_auditoria(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Los tests usan la DB de desarrollo: sin esto cada corrida deja cientos de AuditEntry."""
    if request.node.get_closest_marker("audit") is None:
        monkeypatch.setattr(settings, "AUDIT_REQUESTS", False)
        monkeypatch.setattr(settings, "AUDIT_CAMBIOS", False)


@pytest.fixture
def agente() -> Iterator[str]:
    """User-Agent único de un test con auditoría. Al terminar borra las AuditEntry con ese
    User-Agent y los trails/logs/llamados de esos requests."""
    ua = f"pytest-audit-{uuid.uuid4().hex}"
    yield ua
    with Session(engine) as session:
        requests = select(AuditEntry.request_id).where(AuditEntry.user_agent == ua)
        for tabla in (AuditTrail, AuditLog, AuditCurl):
            session.exec(delete(tabla).where(tabla.request_id.in_(requests)))
        session.exec(delete(AuditEntry).where(AuditEntry.user_agent == ua))
        session.commit()


@pytest.fixture
def client(request: pytest.FixtureRequest) -> TestClient:
    if request.node.get_closest_marker("audit") is not None:
        # Clave en minúsculas: TestClient hace setdefault("user-agent", "testclient").
        return TestClient(app, headers={"user-agent": request.getfixturevalue("agente")})
    return TestClient(app)


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    """Registra un usuario nuevo y devuelve el header Authorization con su token."""
    email = f"test-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register",
        json={"email": email, "name": "Test", "password": "password123"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def puma_handler() -> Iterator[list[Handler]]:
    """Reemplaza el cliente PUMA por uno con MockTransport.

    Devuelve una lista mutable: asignar `puma_handler[0] = fn` cambia lo que responde PUMA.
    """
    holder: list[Handler] = [lambda req: httpx.Response(200, json={"ok": True})]

    def override() -> PumaClient:
        return PumaClient(
            base_url="https://puma.ejemplo.gob.ar",
            api_key="k",
            organismos_url="https://puma.ejemplo.gob.ar/principal/api/v1/organismos",
            empleados_url="https://puma.ejemplo.gob.ar/persona/api/v1/empleados",
            transport=httpx.MockTransport(lambda req: holder[0](req)),
        )

    app.dependency_overrides[get_puma_client] = override
    yield holder
    app.dependency_overrides.pop(get_puma_client, None)
