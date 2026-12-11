"""Tests del CRUD de dictámenes (requieren DB levantada)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.db import engine
from app.models import Escrito, EscritoEvento, utcnow

URL = "/dictamenes"
ANIO = 2026


def _nro() -> int:
    """Número aleatorio: los tests usan la DB de desarrollo y el par (año, nro) es único."""
    return uuid.uuid4().int % 1_000_000_000 + 1


def _escrito(client: TestClient, headers: dict[str, str], estado: str = "finalizado") -> int:
    """Inserta un escrito del usuario de `headers` (el alta real necesita ONLYOFFICE)."""
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    with Session(engine) as s:
        escrito = Escrito(
            user_id=user_id,
            tipo="nota",
            asunto="Asunto",
            destinatario="Juzgado",
            estado=estado,
            finalizado_at=utcnow() if estado == "finalizado" else None,
        )
        s.add(escrito)
        s.commit()
        assert escrito.id is not None
        return escrito.id


def _crear(client: TestClient, headers: dict[str, str], **extra: object) -> dict:
    payload = {"anio": ANIO, "nro_dictamen": _nro(), **extra}
    if "id_escrito" not in payload:
        payload["id_escrito"] = _escrito(client, headers)
    r = client.post(URL, json=payload, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _eventos(escrito_id: int) -> list[str]:
    with Session(engine) as s:
        stmt = (
            select(EscritoEvento.detalle)
            .where(EscritoEvento.escrito_id == escrito_id)
            .order_by(EscritoEvento.id)  # type: ignore[arg-type]
        )
        return list(s.exec(stmt).all())


@pytest.fixture
def otro_headers(client: TestClient) -> dict[str, str]:
    email = f"test-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": "Otro", "password": "password123"}
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- listado y detalle ----------


def test_listar_dictamen(
    client: TestClient, auth_headers: dict[str, str], otro_headers: dict[str, str]
) -> None:
    propio = _crear(client, auth_headers)
    ajeno = _crear(client, otro_headers)
    r = client.get(URL, params={"anio": ANIO, "limit": 200}, headers=auth_headers)
    assert r.status_code == 200
    ids = {d["id"] for d in r.json()}
    assert propio["id"] in ids
    assert ajeno["id"] not in ids


def test_listar_dictamen_filtro_escrito(client: TestClient, auth_headers: dict[str, str]) -> None:
    d = _crear(client, auth_headers)
    _crear(client, auth_headers)
    r = client.get(URL, params={"id_escrito": d["id_escrito"]}, headers=auth_headers)
    assert [x["id"] for x in r.json()] == [d["id"]]


def test_listar_dictamen_sin_auth(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


def test_obtener_dictamen_inexistente(client: TestClient, auth_headers: dict[str, str]) -> None:
    assert client.get(f"{URL}/999999999", headers=auth_headers).status_code == 404


def test_obtener_dictamen_de_otro_usuario(
    client: TestClient, auth_headers: dict[str, str], otro_headers: dict[str, str]
) -> None:
    d = _crear(client, otro_headers)
    assert client.get(f"{URL}/{d['id']}", headers=auth_headers).status_code == 404


# ---------- alta ----------


def test_crear_dictamen_sin_auth(client: TestClient) -> None:
    r = client.post(URL, json={"anio": ANIO, "nro_dictamen": 1, "id_escrito": 1})
    assert r.status_code == 401


def test_crear_dictamen_ok(client: TestClient, auth_headers: dict[str, str]) -> None:
    escrito_id = _escrito(client, auth_headers)
    nro = _nro()
    d = _crear(client, auth_headers, nro_dictamen=nro, id_escrito=escrito_id)
    assert d["id"] > 0
    assert (d["anio"], d["nro_dictamen"], d["id_escrito"]) == (ANIO, nro, escrito_id)
    assert d["created_at"] and d["updated_at"]
    assert _eventos(escrito_id)[-1] == f"Se le asignó el dictamen {nro}/{ANIO}"
    r = client.get(f"{URL}/{d['id']}", headers=auth_headers)
    assert r.status_code == 200
    assert r.json() == d


@pytest.mark.parametrize(
    "cambio",
    [{"anio": 1800}, {"anio": 2200}, {"nro_dictamen": 0}, {"nro_dictamen": -3}, {"anio": "x"}],
)
def test_crear_dictamen_validacion_fallida(
    client: TestClient, auth_headers: dict[str, str], cambio: dict
) -> None:
    payload = {"anio": ANIO, "nro_dictamen": _nro(), "id_escrito": 1, **cambio}
    assert client.post(URL, json=payload, headers=auth_headers).status_code == 422


def test_crear_dictamen_sin_escrito(client: TestClient, auth_headers: dict[str, str]) -> None:
    r = client.post(URL, json={"anio": ANIO, "nro_dictamen": _nro()}, headers=auth_headers)
    assert r.status_code == 422


def test_crear_dictamen_numero_duplicado(
    client: TestClient, auth_headers: dict[str, str], otro_headers: dict[str, str]
) -> None:
    d = _crear(client, auth_headers)
    # El par (año, nro) es único en todo el sistema, no por usuario.
    escrito_otro = _escrito(client, otro_headers)
    payload = {"anio": ANIO, "nro_dictamen": d["nro_dictamen"], "id_escrito": escrito_otro}
    r = client.post(URL, json=payload, headers=otro_headers)
    assert r.status_code == 409
    assert r.json()["detail"] == f"Ya existe el dictamen {d['nro_dictamen']}/{ANIO}"


def test_crear_dictamen_mismo_numero_otro_anio(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    d = _crear(client, auth_headers)
    otro = _crear(client, auth_headers, anio=ANIO - 1, nro_dictamen=d["nro_dictamen"])
    assert otro["nro_dictamen"] == d["nro_dictamen"]


def test_crear_dictamen_escrito_con_dictamen(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    d = _crear(client, auth_headers)
    payload = {"anio": ANIO, "nro_dictamen": _nro(), "id_escrito": d["id_escrito"]}
    r = client.post(URL, json=payload, headers=auth_headers)
    assert r.status_code == 409
    assert r.json()["detail"] == "El escrito ya tiene un dictamen"


def test_crear_dictamen_escrito_borrador(client: TestClient, auth_headers: dict[str, str]) -> None:
    escrito_id = _escrito(client, auth_headers, estado="borrador")
    payload = {"anio": ANIO, "nro_dictamen": _nro(), "id_escrito": escrito_id}
    r = client.post(URL, json=payload, headers=auth_headers)
    assert r.status_code == 409
    assert "finalizado" in r.json()["detail"]


def test_crear_dictamen_escrito_ajeno(
    client: TestClient, auth_headers: dict[str, str], otro_headers: dict[str, str]
) -> None:
    escrito_ajeno = _escrito(client, otro_headers)
    payload = {"anio": ANIO, "nro_dictamen": _nro(), "id_escrito": escrito_ajeno}
    assert client.post(URL, json=payload, headers=auth_headers).status_code == 404


def test_crear_dictamen_escrito_inexistente(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    payload = {"anio": ANIO, "nro_dictamen": _nro(), "id_escrito": 999999999}
    assert client.post(URL, json=payload, headers=auth_headers).status_code == 404


# ---------- modificación ----------


def test_actualizar_dictamen_numero(client: TestClient, auth_headers: dict[str, str]) -> None:
    d = _crear(client, auth_headers)
    nro = _nro()
    r = client.patch(f"{URL}/{d['id']}", json={"nro_dictamen": nro}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["nro_dictamen"] == nro
    assert r.json()["anio"] == ANIO
    assert r.json()["updated_at"] > d["updated_at"]
    assert _eventos(d["id_escrito"])[-1] == (
        f"El dictamen {d['nro_dictamen']}/{ANIO} pasó a ser {nro}/{ANIO}"
    )


def test_actualizar_dictamen_numero_duplicado(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    d1 = _crear(client, auth_headers)
    d2 = _crear(client, auth_headers)
    r = client.patch(
        f"{URL}/{d2['id']}", json={"nro_dictamen": d1["nro_dictamen"]}, headers=auth_headers
    )
    assert r.status_code == 409


def test_actualizar_dictamen_mismo_numero(client: TestClient, auth_headers: dict[str, str]) -> None:
    """Mandar el número que ya tiene no choca consigo mismo."""
    d = _crear(client, auth_headers)
    r = client.patch(
        f"{URL}/{d['id']}",
        json={"anio": d["anio"], "nro_dictamen": d["nro_dictamen"]},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text


def test_actualizar_dictamen_cambiar_escrito(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    d = _crear(client, auth_headers)
    nuevo = _escrito(client, auth_headers)
    r = client.patch(f"{URL}/{d['id']}", json={"id_escrito": nuevo}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["id_escrito"] == nuevo
    numero = f"{d['nro_dictamen']}/{ANIO}"
    assert _eventos(d["id_escrito"])[-1] == f"Se le quitó el dictamen {numero}"
    assert _eventos(nuevo)[-1] == f"Se le asignó el dictamen {numero}"


def test_actualizar_dictamen_a_escrito_con_dictamen(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    d1 = _crear(client, auth_headers)
    d2 = _crear(client, auth_headers)
    r = client.patch(
        f"{URL}/{d2['id']}", json={"id_escrito": d1["id_escrito"]}, headers=auth_headers
    )
    assert r.status_code == 409


def test_actualizar_dictamen_de_otro_usuario(
    client: TestClient, auth_headers: dict[str, str], otro_headers: dict[str, str]
) -> None:
    d = _crear(client, otro_headers)
    r = client.patch(f"{URL}/{d['id']}", json={"nro_dictamen": _nro()}, headers=auth_headers)
    assert r.status_code == 404


# ---------- baja ----------


def test_borrar_dictamen_de_otro_usuario(
    client: TestClient, auth_headers: dict[str, str], otro_headers: dict[str, str]
) -> None:
    d = _crear(client, otro_headers)
    # Ajeno → 404, como en escritos (no revela que existe).
    assert client.delete(f"{URL}/{d['id']}", headers=auth_headers).status_code == 404
    assert client.get(f"{URL}/{d['id']}", headers=otro_headers).status_code == 200


def test_borrar_dictamen_propio_ok(client: TestClient, auth_headers: dict[str, str]) -> None:
    d = _crear(client, auth_headers)
    assert client.delete(f"{URL}/{d['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"{URL}/{d['id']}", headers=auth_headers).status_code == 404
    assert _eventos(d["id_escrito"])[-1] == f"Se le quitó el dictamen {d['nro_dictamen']}/{ANIO}"
    # Liberado: el escrito puede volver a tener dictamen, y el número se puede reusar.
    _crear(client, auth_headers, nro_dictamen=d["nro_dictamen"], id_escrito=d["id_escrito"])


# ---------- constraints de la DB ----------


def test_no_se_borra_escrito_con_dictamen(client: TestClient, auth_headers: dict[str, str]) -> None:
    """ON DELETE RESTRICT: el escrito no se puede borrar mientras tenga dictamen."""
    d = _crear(client, auth_headers)
    with Session(engine) as s:
        s.delete(s.get(Escrito, d["id_escrito"]))
        with pytest.raises(IntegrityError):
            s.commit()
