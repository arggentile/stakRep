"""Tests del CRUD de expedientes (requieren DB levantada)."""

import uuid

from fastapi.testclient import TestClient


def _crear(client: TestClient, headers: dict[str, str], puma: str | None = None) -> dict:
    r = client.post(
        "/expedientes",
        json={"id_expediente_puma": puma or str(uuid.uuid4())},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_listar_expedientes(client: TestClient, auth_headers: dict[str, str]) -> None:
    creado = _crear(client, auth_headers)
    r = client.get(
        "/expedientes",
        params={"id_expediente_puma": creado["id_expediente_puma"]},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert [e["id"] for e in r.json()] == [creado["id"]]


def test_listar_expedientes_varios_id_puma(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Filtro repetible: devuelve solo los expedientes con alguno de esos IDs de PUMA."""
    a = _crear(client, auth_headers)
    b = _crear(client, auth_headers)
    _crear(client, auth_headers)  # no pedido
    sin_local = str(uuid.uuid4())
    r = client.get(
        "/expedientes",
        params=[
            ("id_expediente_puma", a["id_expediente_puma"]),
            ("id_expediente_puma", b["id_expediente_puma"]),
            ("id_expediente_puma", sin_local),
        ],
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert {e["id"] for e in r.json()} == {a["id"], b["id"]}


def test_listar_expedientes_sin_auth(client: TestClient) -> None:
    assert client.get("/expedientes").status_code == 401


def test_crear_expediente_sin_auth(client: TestClient) -> None:
    r = client.post("/expedientes", json={"id_expediente_puma": str(uuid.uuid4())})
    assert r.status_code == 401


def test_crear_expediente_ok(client: TestClient, auth_headers: dict[str, str]) -> None:
    puma = str(uuid.uuid4())
    data = _crear(client, auth_headers, puma)
    assert isinstance(data["id"], int)
    assert data["id_expediente_puma"] == puma
    assert data["fecha_creacion"]
    assert data["updated_at"]


def test_crear_expediente_validacion_fallida(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    r = client.post(
        "/expedientes", json={"id_expediente_puma": "no-es-un-uuid"}, headers=auth_headers
    )
    assert r.status_code == 422


def test_crear_expediente_uuid_no_v4(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.post(
        "/expedientes", json={"id_expediente_puma": str(uuid.uuid1())}, headers=auth_headers
    )
    assert r.status_code == 422


def test_crear_expediente_puma_duplicado(client: TestClient, auth_headers: dict[str, str]) -> None:
    puma = str(uuid.uuid4())
    _crear(client, auth_headers, puma)
    r = client.post("/expedientes", json={"id_expediente_puma": puma}, headers=auth_headers)
    assert r.status_code == 409
    assert r.json()["detail"] == "Ya existe un expediente con ese ID de PUMA"


def test_obtener_expediente_ok(client: TestClient, auth_headers: dict[str, str]) -> None:
    creado = _crear(client, auth_headers)
    r = client.get(f"/expedientes/{creado['id']}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == creado


def test_obtener_expediente_inexistente(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.get("/expedientes/999999999", headers=auth_headers)
    assert r.status_code == 404


def test_borrar_expediente_de_otro_usuario_ok(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    """Sin ownership: cualquier usuario logueado puede borrar."""
    creado = _crear(client, auth_headers)
    r_otro = client.post(
        "/auth/register",
        json={
            "email": f"test-{uuid.uuid4().hex[:12]}@example.com",
            "name": "Otro",
            "password": "password123",
        },
    )
    otro = {"Authorization": f"Bearer {r_otro.json()['access_token']}"}
    r = client.delete(f"/expedientes/{creado['id']}", headers=otro)
    assert r.status_code == 204


def test_borrar_expediente_propio_ok(client: TestClient, auth_headers: dict[str, str]) -> None:
    creado = _crear(client, auth_headers)
    r = client.delete(f"/expedientes/{creado['id']}", headers=auth_headers)
    assert r.status_code == 204
    assert client.get(f"/expedientes/{creado['id']}", headers=auth_headers).status_code == 404


def test_borrar_expediente_sin_auth(client: TestClient, auth_headers: dict[str, str]) -> None:
    creado = _crear(client, auth_headers)
    assert client.delete(f"/expedientes/{creado['id']}").status_code == 401


def test_actualizar_expediente_ok(client: TestClient, auth_headers: dict[str, str]) -> None:
    creado = _crear(client, auth_headers)
    nuevo = str(uuid.uuid4())
    r = client.patch(
        f"/expedientes/{creado['id']}",
        json={"id_expediente_puma": nuevo},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["id_expediente_puma"] == nuevo
    assert data["fecha_creacion"] == creado["fecha_creacion"]
    assert data["updated_at"] > creado["updated_at"]


def test_actualizar_expediente_mismo_puma_ok(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    creado = _crear(client, auth_headers)
    r = client.patch(
        f"/expedientes/{creado['id']}",
        json={"id_expediente_puma": creado["id_expediente_puma"]},
        headers=auth_headers,
    )
    assert r.status_code == 200


def test_actualizar_expediente_puma_duplicado(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    a = _crear(client, auth_headers)
    b = _crear(client, auth_headers)
    r = client.patch(
        f"/expedientes/{b['id']}",
        json={"id_expediente_puma": a["id_expediente_puma"]},
        headers=auth_headers,
    )
    assert r.status_code == 409


def test_actualizar_expediente_validacion_fallida(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    creado = _crear(client, auth_headers)
    r = client.patch(
        f"/expedientes/{creado['id']}",
        json={"id_expediente_puma": "no-es-un-uuid"},
        headers=auth_headers,
    )
    assert r.status_code == 422


def test_actualizar_expediente_inexistente(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    r = client.patch(
        "/expedientes/999999999",
        json={"id_expediente_puma": str(uuid.uuid4())},
        headers=auth_headers,
    )
    assert r.status_code == 404


def test_actualizar_expediente_sin_auth(client: TestClient, auth_headers: dict[str, str]) -> None:
    creado = _crear(client, auth_headers)
    r = client.patch(f"/expedientes/{creado['id']}", json={"id_expediente_puma": str(uuid.uuid4())})
    assert r.status_code == 401
