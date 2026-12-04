"""Fixtures compartidas (requieren DB levantada)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app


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
