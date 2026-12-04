"""Tests de /estados-movimiento (requieren DB levantada)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.cli import hacer_admin
from app.db import engine
from app.models import EstadoMovimiento

URL = "/estados-movimiento"


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    email = f"admin-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": "Admin", "password": "password123"}
    )
    assert r.status_code == 201, r.text
    assert hacer_admin(email) == 0
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


PREFIJO = f"Estado test {uuid.uuid4().hex[:6]}"


@pytest.fixture(autouse=True)
def _borrar_estados_de_prueba() -> Iterator[None]:
    """Los tests corren contra la DB de desarrollo: se borran los estados que crearon."""
    yield
    with Session(engine) as s:
        s.exec(delete(EstadoMovimiento).where(EstadoMovimiento.nombre.startswith(PREFIJO)))  # type: ignore[attr-defined]
        s.commit()


def _nombre() -> str:
    return f"{PREFIJO} {uuid.uuid4().hex[:8]}"


def test_listar_estados(client: TestClient, admin_headers: dict[str, str]) -> None:
    nombre = _nombre()
    creado = client.post(URL, json={"nombre": nombre}, headers=admin_headers).json()
    r = client.get(URL, headers=admin_headers)
    assert r.status_code == 200
    assert {"id": creado["id"], "nombre": nombre} in r.json()


def test_listar_estados_sin_auth(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


def test_crear_estado_ok(client: TestClient, admin_headers: dict[str, str]) -> None:
    nombre = _nombre()
    r = client.post(URL, json={"nombre": f"  {nombre}  "}, headers=admin_headers)
    assert r.status_code == 201
    assert r.json()["nombre"] == nombre
    assert uuid.UUID(r.json()["id"])


def test_crear_estado_sin_ser_admin(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.post(URL, json={"nombre": _nombre()}, headers=auth_headers)
    assert r.status_code == 403


def test_crear_estado_duplicado(client: TestClient, admin_headers: dict[str, str]) -> None:
    nombre = _nombre()
    assert client.post(URL, json={"nombre": nombre}, headers=admin_headers).status_code == 201
    r = client.post(URL, json={"nombre": nombre}, headers=admin_headers)
    assert r.status_code == 409


def test_crear_estado_nombre_vacio(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert client.post(URL, json={"nombre": ""}, headers=admin_headers).status_code == 422
