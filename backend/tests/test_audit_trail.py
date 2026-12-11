"""Tests del audit trail y del helper audit() (requieren DB levantada y la migración 008)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete, select

from app.audit import audit
from app.config import settings
from app.db import engine
from app.models import AuditEntry, AuditLog, AuditTrail, Escrito, Tematica, User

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


def _tematica(session: Session) -> Tematica:
    tem = Tematica(descripcion=f"Audit {uuid.uuid4().hex[:10]}")
    session.add(tem)
    session.commit()
    session.refresh(tem)
    return tem


def _escrito_finalizado(
    client: TestClient, headers: dict[str, str], limpiar: list[tuple[str, str]]
) -> int:
    """Escrito finalizado del usuario de `headers`, para asignarle un dictamen."""
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    with Session(engine) as session:
        esc = Escrito(
            user_id=user_id, tipo="nota", asunto="A", destinatario="D", estado="finalizado"
        )
        session.add(esc)
        session.commit()
        assert esc.id is not None
        limpiar.append(("escrito", str(esc.id)))
        return esc.id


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
        tem = _tematica(session)
        pk = str(tem.id)
        limpiar.append(("tematica", pk))
        nombre_viejo = tem.descripcion
        tem.descripcion = f"{nombre_viejo} editada"
        session.commit()
        session.delete(tem)
        session.commit()

    creado, modificado, borrado = _trails("tematica", pk)
    assert creado.action == "create"
    assert creado.changes["descripcion"] == [None, nombre_viejo]
    assert creado.changes["id"] == [None, int(pk)]
    # Fuera de un request no hay usuario ni request_id.
    assert creado.user_id is None and creado.request_id is None

    assert modificado.action == "update"
    assert modificado.changes == {"descripcion": [nombre_viejo, f"{nombre_viejo} editada"]}

    assert borrado.action == "delete"
    assert borrado.changes["descripcion"] == [f"{nombre_viejo} editada", None]


def test_update_sin_cambios_reales_no_graba(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        tem = _tematica(session)
        limpiar.append(("tematica", str(tem.id)))
        tem.descripcion = tem.descripcion  # marca el atributo, pero el valor es el mismo
        session.commit()
        session.delete(tem)
        session.commit()

    assert [t.action for t in _trails("tematica", str(limpiar[0][1]))] == ["create", "delete"]


def test_rollback_no_deja_trail(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        tem = Tematica(descripcion=f"Audit {uuid.uuid4().hex[:10]}")
        session.add(tem)
        session.flush()
        pk = str(tem.id)
        limpiar.append(("tematica", pk))
        session.rollback()

    assert _trails("tematica", pk) == []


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
        tem = _tematica(session)
        pk = str(tem.id)
        limpiar.append(("tematica", pk))
        audit(session, "tematica.tested", tem)
        session.delete(tem)
        session.commit()

    assert _trails("tematica", pk) == []
    with Session(engine) as session:
        assert session.exec(select(AuditLog).where(AuditLog.model_id == pk)).all() == []


def test_trail_en_request_tiene_usuario_y_request_id(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    limpiar: list[tuple[str, str]],
) -> None:
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]
    escrito_id = _escrito_finalizado(client, auth_headers, limpiar)
    datos = {"anio": 2026, "nro_dictamen": uuid.uuid4().int % 10**9 + 1, "id_escrito": escrito_id}
    r = client.post("/dictamenes", json=datos, headers=auth_headers)
    assert r.status_code == 201, r.text
    pk = str(r.json()["id"])
    limpiar.append(("dictamen", pk))

    with Session(engine) as session:
        entry = session.exec(
            select(AuditEntry).where(
                AuditEntry.user_agent == agente,
                AuditEntry.method == "POST",
                AuditEntry.path == "/dictamenes",
            )
        ).one()
        creado = session.exec(
            select(AuditTrail).where(AuditTrail.model == "dictamen", AuditTrail.model_id == pk)
        ).one()

    assert (creado.action, creado.user_id, creado.request_id) == (
        "create",
        user_id,
        entry.request_id,
    )


def test_audit_helper(limpiar: list[tuple[str, str]]) -> None:
    with Session(engine) as session:
        # Sin PK todavía: audit() hace flush para obtenerla.
        tem = Tematica(descripcion=f"Audit {uuid.uuid4().hex[:10]}")
        session.add(tem)
        audit(session, "tematica.tested", tem, motivo="prueba", cuando=None)
        session.commit()
        pk = str(tem.id)
        limpiar.append(("tematica", pk))
        session.delete(tem)
        session.commit()

        log = session.exec(
            select(AuditLog).where(AuditLog.model == "tematica", AuditLog.model_id == pk)
        ).one()
    assert log.action == "tematica.tested"
    assert log.data == {"motivo": "prueba", "cuando": None}
    assert log.user_id is None


def test_acciones_de_dictamen(
    client: TestClient, auth_headers: dict[str, str], limpiar: list[tuple[str, str]]
) -> None:
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]
    escrito_id = _escrito_finalizado(client, auth_headers, limpiar)
    nro = uuid.uuid4().int % 10**9 + 1

    r = client.post(
        "/dictamenes",
        json={"anio": 2026, "nro_dictamen": nro, "id_escrito": escrito_id},
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    pk = str(r.json()["id"])
    limpiar.append(("dictamen", pk))
    r = client.patch(f"/dictamenes/{pk}", json={"nro_dictamen": nro + 1}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert client.delete(f"/dictamenes/{pk}", headers=auth_headers).status_code == 204

    with Session(engine) as session:
        logs = session.exec(
            select(AuditLog)
            .where(AuditLog.model == "dictamen", AuditLog.model_id == pk)
            .order_by(AuditLog.id)
        ).all()
        acciones = [t.action for t in _trails("dictamen", pk)]
        obtenidos = [(log.action, log.data) for log in logs]
        con_contexto = all(log.user_id == user_id and log.request_id for log in logs)

    assert obtenidos == [
        ("dictamen.created", {"numero": f"{nro}/2026", "id_escrito": escrito_id}),
        ("dictamen.updated", {"campos": ["nro_dictamen"]}),
        ("dictamen.deleted", {"numero": f"{nro + 1}/2026", "id_escrito": escrito_id}),
    ]
    assert con_contexto
    assert acciones == ["create", "update", "delete"]
