"""Tests de /auditoria (consulta solo para admins). Requieren DB levantada y migraciones 007/008."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.cli import hacer_admin
from app.db import engine
from app.models import AuditTrail, Escrito

pytestmark = pytest.mark.audit


def _registrar(client: TestClient, nombre: str) -> tuple[dict[str, str], int, str]:
    email = f"{nombre}-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": nombre, "password": "password123"}
    )
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    return headers, client.get("/auth/me", headers=headers).json()["id"], email


def _borrar_trails(model: str, model_id: int) -> None:
    """Trails hechos fuera de un request (sin request_id): `agente` no los limpia."""
    with Session(engine) as session:
        session.exec(
            delete(AuditTrail).where(
                AuditTrail.model == model, AuditTrail.model_id == str(model_id)
            )
        )
        session.commit()


@pytest.fixture
def admin_headers(client: TestClient) -> Iterator[dict[str, str]]:
    headers, user_id, email = _registrar(client, "admin")
    assert hacer_admin(email) == 0
    yield headers
    _borrar_trails("user", user_id)


def _escrito_finalizado(user_id: int) -> int:
    """Escrito para asignarle un dictamen. La fila la borra `_limpiar_db`; el trail, el test."""
    with Session(engine) as session:
        esc = Escrito(
            user_id=user_id, tipo="nota", asunto="A", destinatario="D", estado="finalizado"
        )
        session.add(esc)
        session.commit()
        assert esc.id is not None
        return esc.id


def test_sin_auth_401(client: TestClient) -> None:
    assert client.get("/auditoria/requests").status_code == 401


def test_no_admin_403(client: TestClient, auth_headers: dict[str, str]) -> None:
    for ruta in ("/auditoria/requests", "/auditoria/cambios", "/auditoria/acciones"):
        r = client.get(ruta, headers=auth_headers)
        assert r.status_code == 403
        assert r.json()["detail"] == "Solo un administrador puede hacer esto"


def test_me_informa_is_admin(client: TestClient, admin_headers: dict[str, str]) -> None:
    assert client.get("/auth/me", headers=admin_headers).json()["is_admin"] is True


def test_listar_requests_con_filtros(client: TestClient, admin_headers: dict[str, str]) -> None:
    headers, user_id, email = _registrar(client, "autor")
    assert client.post("/dictamenes", json={}, headers=headers).status_code == 422

    r = client.get(
        "/auditoria/requests",
        params={"user_id": user_id, "method": "post", "solo_errores": True},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    [entry] = r.json()
    assert entry["path"] == "/dictamenes"
    assert entry["status_code"] == 422
    assert entry["user"] == {"id": user_id, "name": "autor", "email": email}
    assert entry["cambios"] == 0 and entry["acciones"] == 0

    r = client.get(
        "/auditoria/requests", params={"user_id": user_id, "path": "DICTAM"}, headers=admin_headers
    )
    assert len(r.json()) == 1


def test_detalle_con_cambios_y_acciones(client: TestClient, admin_headers: dict[str, str]) -> None:
    headers, user_id, _ = _registrar(client, "autor")
    escrito_id = _escrito_finalizado(user_id)
    nro = uuid.uuid4().int % 10**9 + 1
    r = client.post(
        "/dictamenes",
        json={"anio": 2026, "nro_dictamen": nro, "id_escrito": escrito_id},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    dictamen_id = str(r.json()["id"])

    [entry] = client.get(
        "/auditoria/requests",
        params={"user_id": user_id, "path": "/dictamenes"},
        headers=admin_headers,
    ).json()
    # El evento que deja en el log del escrito no cuenta: escritoevento no tiene trail.
    assert entry["cambios"] == 1 and entry["acciones"] == 1

    r = client.get(f"/auditoria/requests/{entry['request_id']}", headers=admin_headers)
    assert r.status_code == 200, r.text
    detalle = r.json()
    [trail] = detalle["trails"]
    assert (trail["action"], trail["model"], trail["model_id"]) == (
        "create",
        "dictamen",
        dictamen_id,
    )
    assert trail["changes"]["nro_dictamen"] == [None, nro]
    assert trail["user"]["id"] == user_id
    [log] = detalle["logs"]
    assert log["action"] == "dictamen.created"

    cambios = client.get(
        "/auditoria/cambios",
        params={"model": "dictamen", "model_id": dictamen_id},
        headers=admin_headers,
    ).json()
    assert [c["action"] for c in cambios] == ["create"]
    acciones = client.get(
        "/auditoria/acciones",
        params={"action": "dictamen", "model_id": dictamen_id},
        headers=admin_headers,
    ).json()
    assert [a["action"] for a in acciones] == ["dictamen.created"]
    assert "dictamen" in client.get("/auditoria/cambios/modelos", headers=admin_headers).json()

    assert client.delete(f"/dictamenes/{dictamen_id}", headers=headers).status_code == 204
    _borrar_trails("escrito", escrito_id)


def test_detalle_inexistente_404(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.get(f"/auditoria/requests/{uuid.uuid4()}", headers=admin_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Request no encontrado"


def test_limit_fuera_de_rango_422(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.get("/auditoria/requests", params={"limit": 500}, headers=admin_headers)
    assert r.status_code == 422
