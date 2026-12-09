"""Tests de PUT /usuarios/{id}/persona-puma, de get_current_admin y del CLI."""

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.cli import hacer_admin
from app.db import engine
from app.main import app
from app.models import User
from app.puma.client import PumaClient, get_puma_client


def _registrar(client: TestClient) -> tuple[int, str, dict[str, str]]:
    email = f"test-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": "Test", "password": "password123"}
    )
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    return user_id, email, headers


def _usuario(user_id: int) -> User:
    with Session(engine) as s:
        user = s.get(User, user_id)
        assert user is not None
        return user


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    _, email, headers = _registrar(client)
    assert hacer_admin(email) == 0
    return headers


def _asignar(client: TestClient, headers: dict[str, str], user_id: int, persona: str | None):
    return client.put(
        f"/usuarios/{user_id}/persona-puma",
        json={"id_persona_puma": persona},
        headers=headers,
    )


def test_usuario_nuevo_no_es_admin(client: TestClient) -> None:
    user_id, _, _ = _registrar(client)
    assert _usuario(user_id).is_admin is False


def test_asignar_sin_auth(client: TestClient) -> None:
    user_id, _, _ = _registrar(client)
    r = client.put(f"/usuarios/{user_id}/persona-puma", json={"id_persona_puma": None})
    assert r.status_code == 401


def test_asignar_sin_ser_admin(client: TestClient) -> None:
    user_id, _, headers = _registrar(client)
    r = _asignar(client, headers, user_id, str(uuid.uuid4()))
    assert r.status_code == 403
    assert r.json()["detail"] == "Solo un administrador puede hacer esto"
    assert _usuario(user_id).id_persona_puma is None


def test_asignar_ok(client: TestClient, admin_headers: dict[str, str]) -> None:
    user_id, email, _ = _registrar(client)
    persona = str(uuid.uuid4())
    r = _asignar(client, admin_headers, user_id, persona)
    assert r.status_code == 200, r.text
    assert r.json() == {"id": user_id, "email": email, "name": "Test", "id_persona_puma": persona}
    assert str(_usuario(user_id).id_persona_puma) == persona


def test_reasignar_misma_persona_al_mismo_usuario(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    user_id, _, _ = _registrar(client)
    persona = str(uuid.uuid4())
    assert _asignar(client, admin_headers, user_id, persona).status_code == 200
    assert _asignar(client, admin_headers, user_id, persona).status_code == 200


def test_desasignar(client: TestClient, admin_headers: dict[str, str]) -> None:
    user_id, _, _ = _registrar(client)
    _asignar(client, admin_headers, user_id, str(uuid.uuid4()))
    r = _asignar(client, admin_headers, user_id, None)
    assert r.status_code == 200
    assert r.json()["id_persona_puma"] is None
    assert _usuario(user_id).id_persona_puma is None


def test_persona_ya_asignada_a_otro(client: TestClient, admin_headers: dict[str, str]) -> None:
    a, _, _ = _registrar(client)
    b, _, _ = _registrar(client)
    persona = str(uuid.uuid4())
    assert _asignar(client, admin_headers, a, persona).status_code == 200
    r = _asignar(client, admin_headers, b, persona)
    assert r.status_code == 409
    assert _usuario(b).id_persona_puma is None


def test_usuario_inexistente(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert _asignar(client, admin_headers, 999999999, str(uuid.uuid4())).status_code == 404


def test_uuid_invalido(client: TestClient, admin_headers: dict[str, str]) -> None:
    user_id, _, _ = _registrar(client)
    assert _asignar(client, admin_headers, user_id, "no-es-uuid").status_code == 422


def test_persona_asignada_habilita_puma(client: TestClient, admin_headers: dict[str, str]) -> None:
    """Integración: antes de asignar, /puma responde 400; después llega a PUMA con esa persona."""
    user_id, _, headers = _registrar(client)
    persona = str(uuid.uuid4())
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True})

    app.dependency_overrides[get_puma_client] = lambda: PumaClient(
        base_url="https://puma.ejemplo.gob.ar", api_key="k", transport=httpx.MockTransport(handler)
    )
    try:
        assert client.get("/puma/mis-expedientes", headers=headers).status_code == 400
        _asignar(client, admin_headers, user_id, persona)
        assert client.get("/puma/mis-expedientes", headers=headers).status_code == 200
    finally:
        app.dependency_overrides.pop(get_puma_client, None)
    assert vistos[0].url.params["id_persona"] == persona


def test_cli_admin_email_inexistente() -> None:
    assert hacer_admin("no-existe-" + uuid.uuid4().hex + "@example.com") == 1


def test_cli_admin_idempotente(client: TestClient) -> None:
    user_id, email, _ = _registrar(client)
    assert hacer_admin(email) == 0
    assert hacer_admin(email) == 0
    assert _usuario(user_id).is_admin is True


def test_listar_usuarios(client: TestClient, auth_headers: dict[str, str]) -> None:
    yo = client.get("/auth/me", headers=auth_headers).json()
    r = client.get("/usuarios", headers=auth_headers)
    assert r.status_code == 200, r.text
    usuarios = r.json()
    assert {"id": yo["id"], "name": yo["name"]} in usuarios
    # Solo id y nombre: nada de email ni persona de PUMA.
    assert all(set(u) == {"id", "name"} for u in usuarios)


def test_listar_usuarios_sin_auth(client: TestClient) -> None:
    assert client.get("/usuarios").status_code == 401
