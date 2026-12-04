"""Tests del CRUD de movimientos de expediente (requieren DB levantada)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.db import engine
from app.models import Escrito, EstadoMovimiento

URL = "/movimientos-expediente"
FECHA = "2026-11-20T10:30:00-03:00"


@pytest.fixture
def estado_id() -> Iterator[str]:
    """Los estados no tienen endpoints todavía: se crean directo en la DB."""
    with Session(engine) as s:
        estado = EstadoMovimiento(nombre=f"estado-{uuid.uuid4().hex[:12]}")
        s.add(estado)
        s.commit()
        yield str(estado.id)


@pytest.fixture
def expediente_id(client: TestClient, auth_headers: dict[str, str]) -> int:
    r = client.post(
        "/expedientes", json={"id_expediente_puma": str(uuid.uuid4())}, headers=auth_headers
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _crear_escrito(client: TestClient, headers: dict[str, str]) -> int:
    """Inserta un escrito del usuario de `headers` (el alta real necesita ONLYOFFICE)."""
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    with Session(engine) as s:
        escrito = Escrito(user_id=user_id, tipo="nota", asunto="Asunto", destinatario="Juzgado")
        s.add(escrito)
        s.commit()
        assert escrito.id is not None
        return escrito.id


def _payload(expediente_id: int, estado_id: str, **extra: object) -> dict:
    return {
        "id_expediente": expediente_id,
        "id_estado": estado_id,
        "descripcion": "Se presentó el escrito de inicio",
        "fecha_creacion": FECHA,
        **extra,
    }


def _crear(client: TestClient, headers: dict[str, str], payload: dict) -> dict:
    r = client.post(URL, json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- listado ----------


def test_listar_movimientos(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.get(URL, params={"id_expediente": expediente_id}, headers=auth_headers)
    assert r.status_code == 200
    assert [m["id"] for m in r.json()] == [creado["id"]]


def test_listar_movimientos_sin_auth(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


def test_listar_movimientos_orden_por_fecha_desc(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    viejo = _crear(
        client,
        auth_headers,
        _payload(expediente_id, estado_id, fecha_creacion="2025-01-01T00:00:00Z"),
    )
    nuevo = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.get(URL, params={"id_expediente": expediente_id}, headers=auth_headers)
    assert [m["id"] for m in r.json()] == [nuevo["id"], viejo["id"]]


# ---------- alta ----------


def test_crear_movimiento_sin_auth(client: TestClient, expediente_id: int, estado_id: str) -> None:
    assert client.post(URL, json=_payload(expediente_id, estado_id)).status_code == 401


def test_crear_movimiento_ok(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    data = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    assert uuid.UUID(data["id"])
    assert data["id_expediente"] == expediente_id
    assert data["id_estado"] == estado_id
    assert data["descripcion"] == "Se presentó el escrito de inicio"
    assert data["id_escrito"] is None
    assert data["fecha_creacion"].startswith("2026-11-20T13:30:00")  # normalizada a UTC
    assert data["updated_at"]


def test_crear_movimiento_validacion_fallida(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    r = client.post(
        URL, json=_payload(expediente_id, estado_id, descripcion=""), headers=auth_headers
    )
    assert r.status_code == 422


def test_crear_movimiento_fecha_sin_zona_horaria(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    r = client.post(
        URL,
        json=_payload(expediente_id, estado_id, fecha_creacion="2026-11-20T10:30:00"),
        headers=auth_headers,
    )
    assert r.status_code == 422


def test_crear_movimiento_expediente_inexistente(
    client: TestClient, auth_headers: dict[str, str], estado_id: str
) -> None:
    r = client.post(URL, json=_payload(999_999_999, estado_id), headers=auth_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Expediente no encontrado"


def test_crear_movimiento_estado_inexistente(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int
) -> None:
    r = client.post(URL, json=_payload(expediente_id, str(uuid.uuid4())), headers=auth_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Estado no encontrado"


def test_crear_movimiento_con_escrito_propio(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    data = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    assert data["id_escrito"] == escrito_id


def test_crear_movimiento_con_escrito_ajeno(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    otro = client.post(
        "/auth/register",
        json={
            "email": f"otro-{uuid.uuid4().hex[:12]}@example.com",
            "name": "Otro",
            "password": "password123",
        },
    ).json()
    escrito_ajeno = _crear_escrito(client, {"Authorization": f"Bearer {otro['access_token']}"})
    r = client.post(
        URL,
        json=_payload(expediente_id, estado_id, id_escrito=escrito_ajeno),
        headers=auth_headers,
    )
    assert r.status_code == 404


def test_escrito_en_un_solo_movimiento(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    """id_escrito es UNIQUE: relación uno a uno."""
    escrito_id = _crear_escrito(client, auth_headers)
    _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    r = client.post(
        URL, json=_payload(expediente_id, estado_id, id_escrito=escrito_id), headers=auth_headers
    )
    assert r.status_code == 409


def test_varios_movimientos_sin_escrito(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    """El UNIQUE de id_escrito admite varios NULL."""
    _crear(client, auth_headers, _payload(expediente_id, estado_id))
    _crear(client, auth_headers, _payload(expediente_id, estado_id))


# ---------- detalle ----------


def test_obtener_movimiento_ok(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.get(f"{URL}/{creado['id']}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == creado


def test_obtener_movimiento_inexistente(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.get(f"{URL}/{uuid.uuid4()}", headers=auth_headers)
    assert r.status_code == 404


# ---------- modificación ----------


def test_actualizar_movimiento_ok(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.patch(
        f"{URL}/{creado['id']}", json={"descripcion": "Corregido"}, headers=auth_headers
    )
    assert r.status_code == 200
    data = r.json()
    assert data["descripcion"] == "Corregido"
    assert data["fecha_creacion"] == creado["fecha_creacion"]
    assert data["updated_at"] > creado["updated_at"]


def test_actualizar_movimiento_null_en_obligatorio(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.patch(f"{URL}/{creado['id']}", json={"descripcion": None}, headers=auth_headers)
    assert r.status_code == 422


def test_actualizar_movimiento_desvincular_escrito(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    r = client.patch(f"{URL}/{creado['id']}", json={"id_escrito": None}, headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["id_escrito"] is None


def test_actualizar_movimiento_mismo_escrito_no_choca_consigo(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    r = client.patch(f"{URL}/{creado['id']}", json={"id_escrito": escrito_id}, headers=auth_headers)
    assert r.status_code == 200


def test_actualizar_movimiento_inexistente(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    r = client.patch(f"{URL}/{uuid.uuid4()}", json={"descripcion": "x"}, headers=auth_headers)
    assert r.status_code == 404


# ---------- baja ----------


def test_borrar_movimiento_propio_ok(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    assert client.delete(f"{URL}/{creado['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"{URL}/{creado['id']}", headers=auth_headers).status_code == 404


def test_borrar_movimiento_sin_auth(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    assert client.delete(f"{URL}/{creado['id']}").status_code == 401


# ---------- constraints de FK ----------


def test_borrar_expediente_borra_sus_movimientos(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    """ON DELETE CASCADE sobre id_expediente."""
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.delete(f"/expedientes/{expediente_id}", headers=auth_headers)
    assert r.status_code == 204
    assert client.get(f"{URL}/{creado['id']}", headers=auth_headers).status_code == 404


def test_no_se_borra_escrito_vinculado(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    """ON DELETE RESTRICT sobre id_escrito: el endpoint de escritos responde 409."""
    escrito_id = _crear_escrito(client, auth_headers)
    _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    r = client.delete(f"/escritos/{escrito_id}", headers=auth_headers)
    assert r.status_code == 409
    assert "vinculado a un movimiento" in r.json()["detail"]


def test_no_se_borra_estado_en_uso(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    """ON DELETE RESTRICT sobre id_estado."""
    _crear(client, auth_headers, _payload(expediente_id, estado_id))
    with Session(engine) as s:
        estado = s.get(EstadoMovimiento, uuid.UUID(estado_id))
        s.delete(estado)
        with pytest.raises(IntegrityError):
            s.commit()
