"""Tests del CRUD de movimientos de expediente (requieren DB levantada)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, select

from app.db import engine
from app.cli import hacer_admin
from app.main import app
from app.models import Escrito, EscritoEvento, EstadoMovimiento, MovimientoExpediente
from app.onlyoffice.client import get_client

URL = "/movimientos-expediente"
FECHA = "2026-11-20T10:30:00-03:00"


@pytest.fixture
def estado_id() -> Iterator[str]:
    """Estado creado directo en la DB. Al terminar se borra con sus movimientos.

    Los tests corren contra la DB de desarrollo: sin esta limpieza, los estados de prueba
    aparecen en el selector de la pantalla.
    """
    with Session(engine) as s:
        estado = EstadoMovimiento(nombre=f"estado-{uuid.uuid4().hex[:12]}")
        s.add(estado)
        s.commit()
        id_estado = estado.id
    yield str(id_estado)
    with Session(engine) as s:
        s.exec(delete(MovimientoExpediente).where(MovimientoExpediente.id_estado == id_estado))
        s.exec(delete(EstadoMovimiento).where(EstadoMovimiento.id == id_estado))
        s.commit()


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


@pytest.fixture
def sin_onlyoffice() -> Iterator[None]:
    """El alta desde plantilla no habla con ONLYOFFICE, pero el endpoint pide el cliente."""
    app.dependency_overrides[get_client] = lambda: object()
    yield
    app.dependency_overrides.pop(get_client, None)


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


def test_listar_movimientos_incluye_expediente(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.get(URL, params={"id_estado": estado_id}, headers=auth_headers)
    assert r.status_code == 200
    [m] = r.json()
    assert m["expediente"] == {"id": expediente_id, "numero_expediente": None, "caratula": None}


def test_listar_movimientos_paginado(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    ids = {_crear(client, auth_headers, _payload(expediente_id, estado_id))["id"] for _ in range(3)}
    vistos = []
    for offset in (0, 2):
        r = client.get(
            URL, params={"id_estado": estado_id, "limit": 2, "offset": offset}, headers=auth_headers
        )
        assert r.headers["X-Total-Count"] == "3"
        vistos += [m["id"] for m in r.json()]
    # Misma fecha en los tres: el desempate por id evita repetidos o salteados.
    assert sorted(vistos) == sorted(ids)


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_listar_movimientos_paginado_invalido(
    client: TestClient, auth_headers: dict[str, str], params: dict
) -> None:
    assert client.get(URL, params=params, headers=auth_headers).status_code == 422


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


# ---------- respuesta con estado y escrito ----------


def _eventos(escrito_id: int) -> list[str]:
    with Session(engine) as s:
        stmt = select(EscritoEvento).where(EscritoEvento.escrito_id == escrito_id)
        return [e.detalle for e in s.exec(stmt).all()]


def test_respuesta_incluye_estado_y_escrito(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    data = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    assert data["estado"]["id"] == estado_id
    assert data["estado"]["nombre"].startswith("estado-")
    assert data["escrito"]["id"] == escrito_id
    assert data["escrito"]["asunto"] == "Asunto"
    assert data["escrito"]["propio"] is True


def test_escrito_ajeno_no_muestra_asunto(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    otro = client.post(
        "/auth/register",
        json={
            "email": f"otro-{uuid.uuid4().hex[:12]}@example.com",
            "name": "Otro",
            "password": "password123",
        },
    ).json()
    r = client.get(
        f"{URL}/{creado['id']}", headers={"Authorization": f"Bearer {otro['access_token']}"}
    )
    assert r.status_code == 200
    assert r.json()["escrito"]["propio"] is False
    assert r.json()["escrito"]["asunto"] is None


def test_vincular_y_desvincular_quedan_en_el_log_del_escrito(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    client.patch(f"{URL}/{creado['id']}", json={"id_escrito": None}, headers=auth_headers)
    eventos = _eventos(escrito_id)
    assert any(e.startswith("Vinculado al movimiento") for e in eventos)
    assert any(e.startswith("Desvinculado del movimiento") for e in eventos)


def test_borrar_movimiento_deja_el_escrito(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    assert client.delete(f"{URL}/{creado['id']}", headers=auth_headers).status_code == 204
    assert client.get(f"/escritos/{escrito_id}", headers=auth_headers).status_code == 200
    assert any(e.startswith("Desvinculado: se borró") for e in _eventos(escrito_id))


# ---------- alta con escrito nuevo ----------


@pytest.fixture
def yo_id(client: TestClient, auth_headers: dict[str, str]) -> int:
    return client.get("/auth/me", headers=auth_headers).json()["id"]


def _form_escrito(id_destinatario: int, **extra: str) -> dict[str, str]:
    return {
        "tipo": "nota",
        "asunto": "Pedido de informes",
        "id_destinatario": str(id_destinatario),
        **extra,
    }


def test_crear_con_escrito_ok(
    client: TestClient,
    auth_headers: dict[str, str],
    yo_id: int,
    expediente_id: int,
    estado_id: str,
    sin_onlyoffice: None,
) -> None:
    form = {
        "id_expediente": str(expediente_id),
        "id_estado": estado_id,
        "descripcion": "Se pide informe",
        "fecha_creacion": FECHA,
        **_form_escrito(yo_id),
    }
    r = client.post(f"{URL}/con-escrito", data=form, headers=auth_headers)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["descripcion"] == "Se pide informe"
    assert data["escrito"]["estado"] == "borrador"
    assert data["escrito"]["asunto"] == "Pedido de informes"
    assert data["tipo_escrito"] == "nota"
    assert data["asunto"] == "Pedido de informes"
    assert data["id_destinatario"] == yo_id
    assert data["destinatario"]["id"] == yo_id

    escrito = client.get(f"/escritos/{data['escrito']['id']}", headers=auth_headers).json()
    assert escrito["referencia"].startswith("ESC-")
    # En el escrito el destinatario queda como texto: el nombre del usuario.
    assert escrito["destinatario"] == data["destinatario"]["name"]
    assert any(e.startswith("Vinculado al movimiento") for e in _eventos(escrito["id"]))


def test_crear_con_escrito_estado_inexistente_no_crea_escrito(
    client: TestClient,
    auth_headers: dict[str, str],
    yo_id: int,
    expediente_id: int,
    sin_onlyoffice: None,
) -> None:
    antes = len(client.get("/escritos", headers=auth_headers).json())
    form = {
        "id_expediente": str(expediente_id),
        "id_estado": str(uuid.uuid4()),
        "descripcion": "x",
        "fecha_creacion": FECHA,
        **_form_escrito(yo_id),
    }
    r = client.post(f"{URL}/con-escrito", data=form, headers=auth_headers)
    assert r.status_code == 404
    assert len(client.get("/escritos", headers=auth_headers).json()) == antes


def test_crear_con_escrito_tipo_invalido(
    client: TestClient,
    auth_headers: dict[str, str],
    yo_id: int,
    expediente_id: int,
    estado_id: str,
    sin_onlyoffice: None,
) -> None:
    form = {
        "id_expediente": str(expediente_id),
        "id_estado": estado_id,
        "descripcion": "x",
        "fecha_creacion": FECHA,
        **_form_escrito(yo_id, tipo="no-existe"),
    }
    r = client.post(f"{URL}/con-escrito", data=form, headers=auth_headers)
    assert r.status_code == 400
    with Session(engine) as s:
        stmt = select(MovimientoExpediente).where(
            MovimientoExpediente.id_expediente == expediente_id
        )
        assert s.exec(stmt).first() is None


def test_crear_con_escrito_fecha_sin_zona_horaria(
    client: TestClient,
    auth_headers: dict[str, str],
    yo_id: int,
    expediente_id: int,
    estado_id: str,
    sin_onlyoffice: None,
) -> None:
    form = {
        "id_expediente": str(expediente_id),
        "id_estado": estado_id,
        "descripcion": "x",
        "fecha_creacion": "2026-11-20T10:30:00",
        **_form_escrito(yo_id),
    }
    r = client.post(f"{URL}/con-escrito", data=form, headers=auth_headers)
    assert r.status_code == 422


def test_agregar_escrito_a_movimiento(
    client: TestClient,
    auth_headers: dict[str, str],
    yo_id: int,
    expediente_id: int,
    estado_id: str,
    sin_onlyoffice: None,
) -> None:
    creado = _crear(client, auth_headers, _payload(expediente_id, estado_id))
    r = client.post(
        f"{URL}/{creado['id']}/escrito", data=_form_escrito(yo_id), headers=auth_headers
    )
    assert r.status_code == 200, r.text
    assert r.json()["escrito"]["estado"] == "borrador"

    # Un segundo escrito para el mismo movimiento: 409
    r = client.post(
        f"{URL}/{creado['id']}/escrito", data=_form_escrito(yo_id), headers=auth_headers
    )
    assert r.status_code == 409


def test_agregar_escrito_a_movimiento_inexistente(
    client: TestClient, auth_headers: dict[str, str], yo_id: int, sin_onlyoffice: None
) -> None:
    r = client.post(
        f"{URL}/{uuid.uuid4()}/escrito", data=_form_escrito(yo_id), headers=auth_headers
    )
    assert r.status_code == 404


def test_crear_con_escrito_destinatario_inexistente_no_crea_escrito(
    client: TestClient,
    auth_headers: dict[str, str],
    expediente_id: int,
    estado_id: str,
    sin_onlyoffice: None,
) -> None:
    antes = len(client.get("/escritos", headers=auth_headers).json())
    form = {
        "id_expediente": str(expediente_id),
        "id_estado": estado_id,
        "descripcion": "x",
        "fecha_creacion": FECHA,
        **_form_escrito(2_000_000_000),
    }
    r = client.post(f"{URL}/con-escrito", data=form, headers=auth_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Destinatario no encontrado"
    assert len(client.get("/escritos", headers=auth_headers).json()) == antes


def test_vincular_escrito_existente_copia_tipo_y_asunto(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    escrito_id = _crear_escrito(client, auth_headers)
    data = _crear(client, auth_headers, _payload(expediente_id, estado_id, id_escrito=escrito_id))
    assert data["tipo_escrito"] == "nota"
    assert data["asunto"] == "Asunto"
    assert data["id_destinatario"] is None


def test_destinatario_inexistente_en_json(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    r = client.post(
        URL,
        json=_payload(expediente_id, estado_id, id_destinatario=2_000_000_000),
        headers=auth_headers,
    )
    assert r.status_code == 404


def test_crear_y_editar_datos_del_escrito_sin_escrito(
    client: TestClient,
    auth_headers: dict[str, str],
    yo_id: int,
    expediente_id: int,
    estado_id: str,
) -> None:
    payload = _payload(
        expediente_id, estado_id, tipo_escrito="nota", asunto="A", id_destinatario=yo_id
    )
    creado = _crear(client, auth_headers, payload)
    assert (creado["tipo_escrito"], creado["asunto"], creado["id_destinatario"]) == (
        "nota",
        "A",
        yo_id,
    )
    assert creado["destinatario"]["id"] == yo_id

    r = client.patch(
        f"{URL}/{creado['id']}",
        json={"asunto": "B", "tipo_escrito": None, "id_destinatario": None},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert (data["tipo_escrito"], data["asunto"], data["destinatario"]) == (None, "B", None)


SECRETARIA = "75b06766-258b-47bf-b289-af6aa89f01f8"


def test_secretaria_del_movimiento(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    payload = _payload(
        expediente_id, estado_id, id_secretaria=SECRETARIA, secretaria="SECRETARIA JURÍDICA N° 2"
    )
    creado = _crear(client, auth_headers, payload)
    assert creado["id_secretaria"] == SECRETARIA
    assert creado["secretaria"] == "SECRETARIA JURÍDICA N° 2"

    # Id sin descripción (o al revés): 422.
    r = client.patch(
        f"{URL}/{creado['id']}", json={"id_secretaria": str(uuid.uuid4())}, headers=auth_headers
    )
    assert r.status_code == 422

    r = client.patch(
        f"{URL}/{creado['id']}",
        json={"id_secretaria": None, "secretaria": None},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    assert (r.json()["id_secretaria"], r.json()["secretaria"]) == (None, None)


def _admin_headers(client: TestClient) -> dict[str, str]:
    email = f"admin-{uuid.uuid4().hex[:12]}@example.com"
    r = client.post(
        "/auth/register", json={"email": email, "name": "Admin", "password": "password123"}
    )
    assert r.status_code == 201, r.text
    assert hacer_admin(email) == 0
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_catalogos_del_movimiento(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> None:
    admin = _admin_headers(client)
    ids = {}
    for campo, ruta in (
        ("id_objeto_pronunciamiento", "/objetos-pronunciamiento"),
        ("id_tematica", "/tematicas"),
        ("id_criterio_actuacion", "/criterios-actuacion"),
    ):
        r = client.post(ruta, json={"descripcion": f"cat {uuid.uuid4().hex[:8]}"}, headers=admin)
        assert r.status_code == 201, r.text
        ids[campo] = (ruta, r.json())

    payload = _payload(expediente_id, estado_id, **{c: item["id"] for c, (_, item) in ids.items()})
    creado = _crear(client, auth_headers, payload)
    for campo, (_, item) in ids.items():
        assert creado[campo] == item["id"]
        assert creado[campo.removeprefix("id_")] == {
            "id": item["id"],
            "descripcion": item["descripcion"],
        }
    listado = client.get(URL, params={"id_expediente": expediente_id}, headers=auth_headers)
    assert listado.json()[0]["tematica"]["id"] == ids["id_tematica"][1]["id"]

    # Un ítem en uso no se puede borrar del catálogo.
    for ruta, item in ids.values():
        assert client.delete(f"{ruta}/{item['id']}", headers=admin).status_code == 409

    # Inexistente: 404. null: lo quita.
    r = client.patch(f"{URL}/{creado['id']}", json={"id_tematica": 999999}, headers=auth_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Temática no encontrada"
    r = client.patch(
        f"{URL}/{creado['id']}",
        json={"id_tematica": None, "id_criterio_actuacion": None},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert (data["id_tematica"], data["tematica"], data["criterio_actuacion"]) == (None, None, None)
    assert data["id_objeto_pronunciamiento"] == ids["id_objeto_pronunciamiento"][1]["id"]

    # Ya sin uso, se puede borrar.
    ruta, item = ids["id_tematica"]
    assert client.delete(f"{ruta}/{item['id']}", headers=admin).status_code == 204
