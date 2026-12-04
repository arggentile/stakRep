"""Tests del audit trail y del helper audit() (requieren DB levantada y la migración 008)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.audit import audit
from app.config import settings
from app.db import engine
from app.models import AuditEntry, AuditLog, AuditTrail, Category, User

pytestmark = pytest.mark.audit


@pytest.fixture
def limpiar() -> Iterator[list[tuple[str, str]]]:
    """Lista de (tabla, pk) cuyos trails y logs se borran al terminar el test."""
    objetos: list[tuple[str, str]] = []
    yield objetos
    with Session(engine) as session:
        for model, model_id in objetos:
            for tabla in (AuditTrail, AuditLog):
                session.exec(delete(tabla).where(tabla.model == model, tabla.model_id == model_id))
        session.commit()


def _categoria(session: Session) -> Category:
    sufijo = uuid.uuid4().hex[:10]
    cat = Category(name=f"Audit {sufijo}", slug=f"audit-{sufijo}")
    session.add(cat)
    session.commit()
    session.refresh(cat)
    return cat


def _trails(model: str, model_id: str) -> list[AuditTrail]:
    with Session(engine) as session:
        q = (
            select(AuditTrail)
            .where(AuditTrail.model == model, AuditTrail.model_id == model_id)
            .order_by(AuditTrail.id)
        )
        return list(session.exec(q).all())


def test_create_update_delete(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        cat = _categoria(session)
        pk = str(cat.id)
        limpiar.append(("category", pk))
        nombre_viejo = cat.name
        cat.name = f"{nombre_viejo} editada"
        session.commit()
        session.delete(cat)
        session.commit()

    creado, modificado, borrado = _trails("category", pk)
    assert creado.action == "create"
    assert creado.changes["name"] == [None, nombre_viejo]
    assert creado.changes["id"] == [None, int(pk)]
    # Fuera de un request no hay usuario ni request_id.
    assert creado.user_id is None and creado.request_id is None

    assert modificado.action == "update"
    assert modificado.changes == {"name": [nombre_viejo, f"{nombre_viejo} editada"]}

    assert borrado.action == "delete"
    assert borrado.changes["name"] == [f"{nombre_viejo} editada", None]


def test_update_sin_cambios_reales_no_graba(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        cat = _categoria(session)
        limpiar.append(("category", str(cat.id)))
        cat.name = cat.name  # marca el atributo, pero el valor es el mismo
        session.commit()
        session.delete(cat)
        session.commit()

    assert [t.action for t in _trails("category", str(limpiar[0][1]))] == ["create", "delete"]


def test_rollback_no_deja_trail(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        cat = Category(name=f"Audit {uuid.uuid4().hex[:10]}", slug=uuid.uuid4().hex[:10])
        session.add(cat)
        session.flush()
        pk = str(cat.id)
        limpiar.append(("category", pk))
        session.rollback()

    assert _trails("category", pk) == []


def test_campos_ocultos(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        user = User(
            email=f"audit-{uuid.uuid4().hex[:10]}@example.com", name="A", password_hash="secreto"
        )
        session.add(user)
        session.commit()
        pk = str(user.id)
        limpiar.append(("user", pk))
        session.delete(user)
        session.commit()

    creado, borrado = _trails("user", pk)
    assert creado.changes["password_hash"] == [None, "***"]
    assert borrado.changes["password_hash"] == ["***", None]
    assert "secreto" not in str(creado.changes)


def test_desactivado_no_graba(
    limpiar: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "AUDIT_CAMBIOS", False)
    with Session(engine) as session:
        cat = _categoria(session)
        pk = str(cat.id)
        limpiar.append(("category", pk))
        audit(session, "category.tested", cat)
        session.delete(cat)
        session.commit()

    assert _trails("category", pk) == []
    with Session(engine) as session:
        assert session.exec(select(AuditLog).where(AuditLog.model_id == pk)).all() == []


def test_trail_en_request_tiene_usuario_y_request_id(
    client: TestClient, auth_headers: dict[str, str], agente: str
) -> None:
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]
    sufijo = uuid.uuid4().hex[:10]
    datos = {"name": f"Audit {sufijo}", "slug": f"audit-{sufijo}"}
    r = client.post("/categories", json=datos, headers=auth_headers)
    assert r.status_code == 201, r.text
    pk = r.json()["id"]

    with Session(engine) as session:
        entry = session.exec(
            select(AuditEntry).where(
                AuditEntry.user_agent == agente,
                AuditEntry.method == "POST",
                AuditEntry.path == "/categories",
            )
        ).one()
        creado = session.exec(
            select(AuditTrail).where(AuditTrail.model == "category", AuditTrail.model_id == str(pk))
        ).one()
        esperado = ("create", user_id, entry.request_id)
        obtenido = (creado.action, creado.user_id, creado.request_id)
        # La categoría es visible en la UI: se borra. Ese delete no tiene request_id.
        session.delete(session.get(Category, pk))
        session.commit()
        session.exec(
            delete(AuditTrail).where(AuditTrail.model == "category", AuditTrail.model_id == str(pk))
        )
        session.commit()

    assert obtenido == esperado


def test_audit_helper(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        # Sin PK todavía: audit() hace flush para obtenerla.
        cat = Category(name=f"Audit {uuid.uuid4().hex[:10]}", slug=uuid.uuid4().hex[:10])
        session.add(cat)
        audit(session, "category.tested", cat, motivo="prueba", cuando=None)
        session.commit()
        pk = str(cat.id)
        limpiar.append(("category", pk))
        session.delete(cat)
        session.commit()

        log = session.exec(
            select(AuditLog).where(AuditLog.model == "category", AuditLog.model_id == pk)
        ).one()
    assert log.action == "category.tested"
    assert log.data == {"motivo": "prueba", "cuando": None}
    assert log.user_id is None


def test_acciones_de_post(
    client: TestClient, auth_headers: dict[str, str], limpiar: list[tuple[str, str]]
) -> None:
    with Session(engine) as session:
        cat = _categoria(session)
        cat_id = cat.id
    limpiar.append(("category", str(cat_id)))
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]

    r = client.post(
        "/posts",
        json={"title": "Post auditado", "content": "Contenido", "category_id": cat_id},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    post_id = r.json()["id"]
    r = client.patch(f"/posts/{post_id}", json={"title": "Editado"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert client.delete(f"/posts/{post_id}", headers=auth_headers).status_code == 204

    with Session(engine) as session:
        logs = session.exec(
            select(AuditLog)
            .where(AuditLog.model == "post", AuditLog.model_id == str(post_id))
            .order_by(AuditLog.id)
        ).all()
        acciones = [t.action for t in _trails("post", str(post_id))]
        obtenidos = [(log.action, log.data) for log in logs]
        con_contexto = all(log.user_id == user_id and log.request_id for log in logs)
        session.delete(session.get(Category, cat_id))
        session.commit()

    assert obtenidos == [
        ("post.created", {"title": "Post auditado", "category_id": cat_id}),
        ("post.updated", {"campos": ["title"]}),
        ("post.deleted", {"title": "Editado"}),
    ]
    assert con_contexto
    assert acciones == ["create", "update", "delete"]
