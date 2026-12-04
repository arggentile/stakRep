"""Tests del middleware de auditoría (requieren DB levantada y la migración 007)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.audit.middleware import _guardar
from app.db import engine
from app.main import app
from app.models import AuditEntry

pytestmark = pytest.mark.audit


@pytest.fixture
def agente() -> Iterator[str]:
    """User-Agent único para encontrar las entradas del test; las borra al terminar."""
    ua = f"pytest-audit-{uuid.uuid4().hex}"
    yield ua
    with Session(engine) as session:
        session.exec(delete(AuditEntry).where(AuditEntry.user_agent == ua))
        session.commit()


@pytest.fixture
def client(agente: str) -> TestClient:
    """Todo request del test (incluido el registro de `auth_headers`) lleva el User-Agent único."""
    return TestClient(app, headers={"user-agent": agente})


def _entradas(ua: str) -> list[AuditEntry]:
    """Entradas del test, sin el registro de usuario que hace `auth_headers`."""
    with Session(engine) as session:
        q = (
            select(AuditEntry)
            .where(AuditEntry.user_agent == ua, AuditEntry.path != "/auth/register")
            .order_by(AuditEntry.id)
        )
        return list(session.exec(q).all())


def test_post_autenticado_graba_usuario_y_ruta(
    client: TestClient, auth_headers: dict[str, str], agente: str
) -> None:
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]
    # Body inválido: se audita igual y no deja una categoría visible en la UI.
    r = client.post("/categories", json={}, headers={**auth_headers, "User-Agent": agente})
    assert r.status_code == 422

    [entry] = _entradas(agente)
    assert entry.user_id == user_id
    assert entry.method == "POST"
    assert entry.path == "/categories"
    assert entry.route == "/categories"
    assert entry.status_code == 422
    assert entry.duration_ms >= 0
    assert entry.created_at.tzinfo is not None


def test_ruta_con_parametros_guarda_la_plantilla(
    client: TestClient, auth_headers: dict[str, str], agente: str
) -> None:
    r = client.delete("/posts/999999999", headers={**auth_headers, "User-Agent": agente})
    assert r.status_code == 404

    [entry] = _entradas(agente)
    assert entry.path == "/posts/999999999"
    assert entry.route == "/posts/{post_id}"


def test_post_anonimo_graba_sin_usuario(client: TestClient, agente: str) -> None:
    r = client.post(
        "/auth/login",
        json={"email": "nadie@example.com", "password": "incorrecta"},
        headers={"User-Agent": agente},
    )
    assert r.status_code == 401

    [entry] = _entradas(agente)
    assert entry.user_id is None
    assert entry.status_code == 401


def test_get_no_se_audita(client: TestClient, auth_headers: dict[str, str], agente: str) -> None:
    r = client.get("/auth/me", headers={**auth_headers, "User-Agent": agente})
    assert r.status_code == 200
    assert _entradas(agente) == []


def test_no_guarda_query_string(client: TestClient, agente: str) -> None:
    client.post("/auth/login?firma=secreta", json={}, headers={"User-Agent": agente})

    [entry] = _entradas(agente)
    assert entry.path == "/auth/login"


def test_ruta_inexistente_queda_sin_plantilla(client: TestClient, agente: str) -> None:
    r = client.post("/no-existe", headers={"User-Agent": agente})
    assert r.status_code == 404

    [entry] = _entradas(agente)
    assert entry.route is None
    assert entry.status_code == 404


def test_error_al_grabar_no_se_propaga(agente: str) -> None:
    # user_id inexistente: viola la FK. Se loguea, no explota.
    _guardar(
        AuditEntry(
            request_id=uuid.uuid4(),
            user_id=-1,
            method="POST",
            path="/x",
            status_code=200,
            duration_ms=0,
            user_agent=agente,
        )
    )
    assert _entradas(agente) == []
