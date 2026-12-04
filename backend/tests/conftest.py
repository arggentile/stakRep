"""Fixtures compartidas (requieren DB levantada)."""

import uuid
from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.puma.client import PumaClient, get_puma_client
from tests.puma_utils import Handler


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "audit: deja activa la auditoría de requests")


@pytest.fixture(autouse=True)
def _sin_auditoria(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Los tests usan la DB de desarrollo: sin esto cada corrida deja cientos de AuditEntry."""
    if request.node.get_closest_marker("audit") is None:
        monkeypatch.setattr(settings, "AUDIT_REQUESTS", False)


@pytest.fixture
def client() -> TestClient:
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
            transport=httpx.MockTransport(lambda req: holder[0](req)),
        )

    app.dependency_overrides[get_puma_client] = override
    yield holder
    app.dependency_overrides.pop(get_puma_client, None)
