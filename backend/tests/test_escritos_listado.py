"""Listado paginado de escritos (`GET /escritos`). Requiere la DB levantada."""

import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.db import engine
from app.models import Escrito


def _escrito(client: TestClient, headers: dict[str, str], asunto: str) -> int:
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    with Session(engine) as s:
        e = Escrito(user_id=user_id, tipo="nota", asunto=asunto, destinatario="Juzgado")
        s.add(e)
        s.commit()
        assert e.id is not None
        return e.id


def _listar(client: TestClient, headers: dict[str, str], **params) -> tuple[list[int], int]:
    r = client.get("/escritos", params=params, headers=headers)
    assert r.status_code == 200, r.text
    return [e["id"] for e in r.json()], int(r.headers["X-Total-Count"])


def test_paginado_con_total(client: TestClient, auth_headers: dict[str, str]) -> None:
    ids = [_escrito(client, auth_headers, f"Asunto {i}") for i in range(5)]
    vistos = []
    for offset in (0, 2, 4):
        pagina, total = _listar(client, auth_headers, limit=2, offset=offset)
        assert total == 5
        vistos += pagina
    assert sorted(vistos) == sorted(ids)
    assert len(set(vistos)) == 5


def test_busqueda(client: TestClient, auth_headers: dict[str, str]) -> None:
    _escrito(client, auth_headers, "Pedido de informe")
    buscado = _escrito(client, auth_headers, "Oficio al Registro Civil")
    assert _listar(client, auth_headers, q="registro") == ([buscado], 1)
    assert _listar(client, auth_headers, q="nada-que-ver") == ([], 0)


def test_no_lista_ajenos(client: TestClient, auth_headers: dict[str, str]) -> None:
    _escrito(client, auth_headers, "Mío")
    r = client.post(
        "/auth/register",
        json={
            "email": f"test-{uuid.uuid4().hex[:12]}@example.com",
            "name": "Otro",
            "password": "password123",
        },
    )
    assert r.status_code == 201, r.text
    otro = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert _listar(client, otro) == ([], 0)
