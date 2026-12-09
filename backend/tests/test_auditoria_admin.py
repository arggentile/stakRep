"""Tests de /auditoria (consulta solo para admins). Requieren DB levantada y migraciones 007/008."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.cli import hacer_admin
from app.db import engine
from app.models import AuditTrail, Category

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


@pytest.fixture
def categoria() -> Iterator[int]:
    sufijo = uuid.uuid4().hex[:10]
    with Session(engine) as session:
        cat = Category(name=f"Audit {sufijo}", slug=f"audit-{sufijo}")
        session.add(cat)
        session.commit()
        cat_id = cat.id
    assert cat_id is not None
    yield cat_id
    with Session(engine) as session:
        session.delete(session.get(Category, cat_id))
        session.commit()
    _borrar_trails("category", cat_id)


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
    assert client.post("/categories", json={}, headers=headers).status_code == 422

    r = client.get(
        "/auditoria/requests",
        params={"user_id": user_id, "method": "post", "solo_errores": True},
        headers=admin_headers,
    )
    assert r.status_code == 200, r.text
    [entry] = r.json()
    assert entry["path"] == "/categories"
    assert entry["status_code"] == 422
    assert entry["user"] == {"id": user_id, "name": "autor", "email": email}
    assert entry["cambios"] == 0 and entry["acciones"] == 0

    r = client.get(
        "/auditoria/requests", params={"user_id": user_id, "path": "CATEGOR"}, headers=admin_headers
    )
    assert len(r.json()) == 1


def test_detalle_con_cambios_y_acciones(
    client: TestClient, admin_headers: dict[str, str], categoria: int
) -> None:
    headers, user_id, _ = _registrar(client, "autor")
    r = client.post(
        "/posts",
        json={"title": "Auditado", "content": "Texto", "category_id": categoria},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    post_id = str(r.json()["id"])

    [entry] = client.get(
        "/auditoria/requests", params={"user_id": user_id, "path": "/posts"}, headers=admin_headers
    ).json()
    assert entry["cambios"] == 1 and entry["acciones"] == 1

    r = client.get(f"/auditoria/requests/{entry['request_id']}", headers=admin_headers)
    assert r.status_code == 200, r.text
    detalle = r.json()
    [trail] = detalle["trails"]
    assert (trail["action"], trail["model"], trail["model_id"]) == ("create", "post", post_id)
    assert trail["changes"]["title"] == [None, "Auditado"]
    assert trail["user"]["id"] == user_id
    [log] = detalle["logs"]
    assert log["action"] == "post.created"

    cambios = client.get(
        "/auditoria/cambios", params={"model": "post", "model_id": post_id}, headers=admin_headers
    ).json()
    assert [c["action"] for c in cambios] == ["create"]
    acciones = client.get(
        "/auditoria/acciones", params={"action": "post", "model_id": post_id}, headers=admin_headers
    ).json()
    assert [a["action"] for a in acciones] == ["post.created"]
    assert "post" in client.get("/auditoria/cambios/modelos", headers=admin_headers).json()

    assert client.delete(f"/posts/{post_id}", headers=headers).status_code == 204


def test_detalle_inexistente_404(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.get(f"/auditoria/requests/{uuid.uuid4()}", headers=admin_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Request no encontrado"


def test_limit_fuera_de_rango_422(client: TestClient, admin_headers: dict[str, str]) -> None:
    r = client.get("/auditoria/requests", params={"limit": 500}, headers=admin_headers)
    assert r.status_code == 422
