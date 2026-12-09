"""Tests de los llamados a servicios externos en la auditoría (tabla auditcurl, migración 009).

El `client` de los tests con marker `audit` manda el User-Agent de `agente` (ver conftest), que
al terminar borra las entries y los llamados de esos requests.
"""

import asyncio
import json
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.audit.contexto import ContextoAudit, _contexto
from app.audit.http import ClienteAuditado, ocultar
from app.cli import hacer_admin
from app.config import settings
from app.db import engine
from app.models import AuditCurl, AuditEntry
from tests.puma_utils import Handler, asociar_persona

pytestmark = pytest.mark.audit


@pytest.fixture(autouse=True)
def _sin_trail(monkeypatch: pytest.MonkeyPatch) -> None:
    """`asociar_persona` y `hacer_admin` cambian el usuario fuera de un request: con el trail
    prendido dejarían filas sin request_id que `agente` no borra. Acá no se prueba el trail."""
    monkeypatch.setattr(settings, "AUDIT_CAMBIOS", False)


def _entry_y_llamados(ua: str, path: str) -> tuple[AuditEntry, list[AuditCurl]]:
    with Session(engine) as session:
        entry = session.exec(
            select(AuditEntry).where(AuditEntry.user_agent == ua, AuditEntry.path == path)
        ).one()
        llamados = session.exec(
            select(AuditCurl)
            .where(AuditCurl.request_id == entry.request_id)
            .order_by(col(AuditCurl.id))
        ).all()
        return entry, list(llamados)


def _mis_expedientes(client: TestClient, headers: dict[str, str], agente: str) -> httpx.Response:
    asociar_persona(client, headers)
    return client.get(
        "/puma/mis-expedientes?caratula=perez", headers={**headers, "User-Agent": agente}
    )


# ---------- Enmascarado ----------


def test_ocultar_enmascara_credenciales() -> None:
    assert ocultar("https://x/a?id=1&apikey=SECRETA&b=2") == "https://x/a?id=1&apikey=***&b=2"
    assert ocultar('{"c": "forcesave", "token": "eyJ.a.b"}') == '{"c": "forcesave", "token": "***"}'
    # Una URL firmada dentro de un JSON.
    assert ocultar('{"url": "http://backend/doc?id=3&firma=abc"}') == (
        '{"url": "http://backend/doc?id=3&firma=***"}'
    )
    # No confunde una clave que solo termina igual.
    assert ocultar("doc_token_id=5") == "doc_token_id=5"


# ---------- Llamados a PUMA desde un request ----------


def test_get_a_puma_graba_entry_y_llamado(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    puma_handler: list[Handler],
) -> None:
    puma_handler[0] = lambda req: httpx.Response(200, json={"success": True, "data": {"n": 1}})
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]

    r = _mis_expedientes(client, auth_headers, agente)
    assert r.status_code == 200

    entry, [llamado] = _entry_y_llamados(agente, "/puma/mis-expedientes")
    assert entry.method == "GET"
    assert entry.user_id == user_id
    assert llamado.servicio == "puma"
    assert llamado.user_id == user_id
    assert llamado.method == "GET"
    assert "apikey=***" in llamado.url
    assert "caratula=perez" in llamado.url
    assert llamado.status_code == 200
    assert json.loads(llamado.response_body or "") == {"success": True, "data": {"n": 1}}
    assert llamado.response_size == len(llamado.response_body or "")
    assert llamado.request_body is None
    assert llamado.error is None
    assert llamado.created_at.tzinfo is not None


def test_puma_con_error_graba_el_status_de_puma(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    puma_handler: list[Handler],
) -> None:
    puma_handler[0] = lambda req: httpx.Response(500, text="Internal Server Error")

    r = _mis_expedientes(client, auth_headers, agente)
    assert r.status_code == 502

    entry, [llamado] = _entry_y_llamados(agente, "/puma/mis-expedientes")
    assert entry.status_code == 502
    assert llamado.status_code == 500
    assert llamado.response_body == "Internal Server Error"


def test_puma_sin_respuesta_graba_el_error(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    puma_handler: list[Handler],
) -> None:
    def timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("se agotó el tiempo", request=req)

    puma_handler[0] = timeout

    r = _mis_expedientes(client, auth_headers, agente)
    assert r.status_code == 502

    _, [llamado] = _entry_y_llamados(agente, "/puma/mis-expedientes")
    assert llamado.status_code is None
    assert llamado.response_body is None
    assert llamado.error == "ReadTimeout: se agotó el tiempo"


def test_body_largo_se_trunca(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    puma_handler: list[Handler],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_LLAMADAS_MAX_BODY", 50)
    puma_handler[0] = lambda req: httpx.Response(200, json={"data": "x" * 500})

    assert _mis_expedientes(client, auth_headers, agente).status_code == 200

    _, [llamado] = _entry_y_llamados(agente, "/puma/mis-expedientes")
    assert len(llamado.response_body or "") == 50
    assert (llamado.response_size or 0) > 500


def test_apagado_no_graba_el_get(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    puma_handler: list[Handler],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "AUDIT_LLAMADAS", False)

    assert _mis_expedientes(client, auth_headers, agente).status_code == 200

    with Session(engine) as session:
        q = select(AuditEntry).where(AuditEntry.user_agent == agente, AuditEntry.method == "GET")
        assert session.exec(q).all() == []


# ---------- ClienteAuditado directo ----------


def _llamar(cliente: ClienteAuditado, ctx: ContextoAudit | None, **kwargs: object) -> None:
    async def correr() -> None:
        token = _contexto.set(ctx)
        try:
            await cliente.post("http://onlyoffice/command", **kwargs)  # type: ignore[arg-type]
        finally:
            _contexto.reset(token)
            await cliente.aclose()

    asyncio.run(correr())


def _cliente(handler: Handler) -> ClienteAuditado:
    return ClienteAuditado(servicio="onlyoffice", transport=httpx.MockTransport(handler))


def test_oculta_token_y_authorization_del_request() -> None:
    ctx = ContextoAudit()
    _llamar(
        _cliente(lambda req: httpx.Response(200, json={"error": 0})),
        ctx,
        json={"c": "forcesave", "key": "k1", "token": "eyJ.secreto"},
        headers={"Authorization": "Bearer eyJ.secreto"},
    )

    [llamado] = ctx.llamadas
    assert llamado.request_id == ctx.request_id
    assert llamado.request_headers["authorization"] == "***"
    assert json.loads(llamado.request_body or "") == {
        "c": "forcesave",
        "key": "k1",
        "token": "***",
    }
    assert "eyJ.secreto" not in json.dumps(llamado.model_dump(mode="json"))


def test_respuesta_binaria_guarda_solo_el_tamanio() -> None:
    ctx = ContextoAudit()
    docx = b"PK\x03\x04" + b"\x00" * 100
    _llamar(
        _cliente(
            lambda req: httpx.Response(
                200, content=docx, headers={"content-type": "application/octet-stream"}
            )
        ),
        ctx,
    )

    [llamado] = ctx.llamadas
    assert llamado.response_body is None
    assert llamado.response_size == len(docx)


def test_fuera_de_un_request_no_registra() -> None:
    # Sin contexto (CLI, healthcheck): llama igual y no falla.
    _llamar(_cliente(lambda req: httpx.Response(200, text="true")), None)


# ---------- Consulta (/auditoria) ----------


def test_admin_ve_los_llamados(
    client: TestClient,
    auth_headers: dict[str, str],
    agente: str,
    puma_handler: list[Handler],
) -> None:
    puma_handler[0] = lambda req: httpx.Response(200, json={"ok": True})
    assert _mis_expedientes(client, auth_headers, agente).status_code == 200
    entry, [llamado] = _entry_y_llamados(agente, "/puma/mis-expedientes")

    # Un usuario común no puede ver la auditoría.
    assert client.get("/auditoria/llamadas", headers=auth_headers).status_code == 403

    email = f"admin-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": "Admin", "password": "password123"}
    )
    admin = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert hacer_admin(email) == 0

    r = client.get(
        "/auditoria/llamadas", params={"servicio": "puma", "url": "caratula=perez"}, headers=admin
    )
    assert r.status_code == 200
    fila = next(f for f in r.json() if f["id"] == llamado.id)
    assert fila["request_id"] == str(entry.request_id)
    assert "response_body" not in fila  # el listado no trae bodies

    r = client.get(f"/auditoria/requests/{entry.request_id}", headers=admin)
    assert r.status_code == 200
    detalle = r.json()
    assert detalle["llamadas"] == 1
    [curl] = detalle["curls"]
    assert json.loads(curl["response_body"]) == {"ok": True}
    assert curl["request_headers"]["accept"] == "application/json"
