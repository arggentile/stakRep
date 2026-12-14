"""Tests de /objetos-pronunciamiento (requieren DB levantada).

Los objetos creados los borra al final el fixture de sesión `_limpiar_db`.
"""

import uuid
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.cli import hacer_admin

URL = "/objetos-pronunciamiento"


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    email = f"admin-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": "Admin", "password": "password123"}
    )
    assert r.status_code == 201, r.text
    assert hacer_admin(email) == 0
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _descripcion() -> str:
    return f"Objeto test {uuid.uuid4().hex[:8]}"


def _crear(client: TestClient, headers: dict[str, str], descripcion: str | None = None) -> dict:
    r = client.post(URL, json={"descripcion": descripcion or _descripcion()}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_listar_objeto_pronunciamiento(client: TestClient, admin_headers: dict[str, str]) -> None:
    creado = _crear(client, admin_headers)
    r = client.get(URL, params={"q": creado["descripcion"]}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == [creado]


def test_listar_objeto_pronunciamiento_sin_auth(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


def test_listar_objeto_pronunciamiento_paginado(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    prefijo = _descripcion()
    for sufijo in ("a", "b", "c"):
        _crear(client, admin_headers, f"{prefijo} {sufijo}")
    r = client.get(URL, params={"q": prefijo, "limit": 2, "offset": 1}, headers=admin_headers)
    assert r.status_code == 200
    assert [c["descripcion"] for c in r.json()] == [f"{prefijo} b", f"{prefijo} c"]


def test_crear_objeto_pronunciamiento_sin_auth(client: TestClient) -> None:
    assert client.post(URL, json={"descripcion": _descripcion()}).status_code == 401


def test_crear_objeto_pronunciamiento_sin_ser_admin(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    r = client.post(URL, json={"descripcion": _descripcion()}, headers=auth_headers)
    assert r.status_code == 403


def test_crear_objeto_pronunciamiento_ok(client: TestClient, admin_headers: dict[str, str]) -> None:
    descripcion = _descripcion()
    r = client.post(URL, json={"descripcion": f"  {descripcion}  "}, headers=admin_headers)
    assert r.status_code == 201
    body = r.json()
    assert isinstance(body["id"], int)
    assert body["descripcion"] == descripcion
    creado = datetime.fromisoformat(body["created_at"])
    assert creado.tzinfo is not None
    assert datetime.fromisoformat(body["updated_at"]) >= creado


@pytest.mark.parametrize("descripcion", ["", "   ", "x" * 101])
def test_crear_objeto_pronunciamiento_validacion_fallida(
    client: TestClient, admin_headers: dict[str, str], descripcion: str
) -> None:
    r = client.post(URL, json={"descripcion": descripcion}, headers=admin_headers)
    assert r.status_code == 422


def test_crear_objeto_pronunciamiento_duplicado(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    creado = _crear(client, admin_headers)
    r = client.post(URL, json={"descripcion": creado["descripcion"]}, headers=admin_headers)
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya existe un objeto de pronunciamiento con esa descripción"


def test_obtener_objeto_pronunciamiento(client: TestClient, admin_headers: dict[str, str]) -> None:
    creado = _crear(client, admin_headers)
    r = client.get(f"{URL}/{creado['id']}", headers=admin_headers)
    assert r.status_code == 200
    assert r.json() == creado


def test_obtener_objeto_pronunciamiento_inexistente(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    assert client.get(f"{URL}/999999999", headers=auth_headers).status_code == 404


def test_actualizar_objeto_pronunciamiento_ok(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    creado = _crear(client, admin_headers)
    nueva = _descripcion()
    r = client.patch(f"{URL}/{creado['id']}", json={"descripcion": nueva}, headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["descripcion"] == nueva
    assert body["created_at"] == creado["created_at"]
    assert datetime.fromisoformat(body["updated_at"]) > datetime.fromisoformat(creado["updated_at"])


def test_actualizar_objeto_pronunciamiento_misma_descripcion(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    creado = _crear(client, admin_headers)
    r = client.patch(
        f"{URL}/{creado['id']}", json={"descripcion": creado["descripcion"]}, headers=admin_headers
    )
    assert r.status_code == 200


def test_actualizar_objeto_pronunciamiento_duplicado(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    uno = _crear(client, admin_headers)
    otro = _crear(client, admin_headers)
    r = client.patch(
        f"{URL}/{otro['id']}", json={"descripcion": uno["descripcion"]}, headers=admin_headers
    )
    assert r.status_code == 409


def test_actualizar_objeto_pronunciamiento_sin_ser_admin(
    client: TestClient, admin_headers: dict[str, str], auth_headers: dict[str, str]
) -> None:
    creado = _crear(client, admin_headers)
    r = client.patch(
        f"{URL}/{creado['id']}", json={"descripcion": _descripcion()}, headers=auth_headers
    )
    assert r.status_code == 403


def test_borrar_objeto_pronunciamiento_sin_ser_admin(
    client: TestClient, admin_headers: dict[str, str], auth_headers: dict[str, str]
) -> None:
    creado = _crear(client, admin_headers)
    assert client.delete(f"{URL}/{creado['id']}", headers=auth_headers).status_code == 403
    assert client.get(f"{URL}/{creado['id']}", headers=admin_headers).status_code == 200


def test_borrar_objeto_pronunciamiento_ok(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    creado = _crear(client, admin_headers)
    assert client.delete(f"{URL}/{creado['id']}", headers=admin_headers).status_code == 204
    assert client.get(f"{URL}/{creado['id']}", headers=admin_headers).status_code == 404


def test_borrar_objeto_pronunciamiento_inexistente(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    assert client.delete(f"{URL}/999999999", headers=admin_headers).status_code == 404
