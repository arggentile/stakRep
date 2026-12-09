"""Tests de GET /expedientes/{id}/puma/detalle y /puma/movimientos."""

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from tests.puma_utils import Handler, asociar_persona


def _crear(client: TestClient, headers: dict[str, str]) -> dict:
    r = client.post("/expedientes", json={"id_expediente_puma": str(uuid.uuid4())}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_detalle_puma_ok(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    persona = asociar_persona(client, auth_headers)
    exp = _crear(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True, "data": {"caratula": "Pérez c/ García"}})

    puma_handler[0] = handler
    r = client.get(
        f"/expedientes/{exp['id']}/puma/detalle",
        params={"expand": "intervinientes"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"]["caratula"] == "Pérez c/ García"
    req = vistos[0]
    assert req.url.path.endswith("/expediente/detalle-expediente")
    assert req.url.params["id_expediente"] == exp["id_expediente_puma"]
    assert req.url.params["id_persona"] == persona
    assert req.url.params["expand"] == "intervinientes"
    url_puma = r.headers["x-puma-url"]
    assert url_puma.startswith(
        "https://puma.ejemplo.gob.ar/test-expjud-choique-detalle-expediente/"
    )
    assert f"id_expediente={exp['id_expediente_puma']}" in url_puma
    assert "apikey=***" in url_puma


def test_detalle_puma_guarda_datos(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    exp = _crear(client, auth_headers)
    campos = ("caratula", "numero_expediente", "estado_expediente", "tipo_proceso")
    assert all(exp[c] is None for c in campos)

    data = {
        "caratula": "Pérez c/ García s/ daños",
        "numero_expediente": "VI-00171-F-2022",
        "estado_expediente": "EN TRAMITE",
        "tipo_proceso": " PROCESOS ESPECIALES ",
    }
    puma_handler[0] = lambda req: httpx.Response(200, json={"success": True, "data": data})
    assert client.get(f"/expedientes/{exp['id']}/puma/detalle", headers=auth_headers).is_success
    r = client.get(f"/expedientes/{exp['id']}", headers=auth_headers).json()
    assert r["caratula"] == "Pérez c/ García s/ daños"
    assert r["numero_expediente"] == "VI-00171-F-2022"
    assert r["estado_expediente"] == "EN TRAMITE"
    assert r["tipo_proceso"] == "PROCESOS ESPECIALES"
    assert r["updated_at"] == exp["updated_at"]  # no cuenta como edición

    # Cambia un campo y faltan otros: se actualiza el que vino y se conservan los demás.
    puma_handler[0] = lambda req: httpx.Response(
        200, json={"success": True, "data": {"estado_expediente": "ARCHIVADO", "caratula": ""}}
    )
    client.get(f"/expedientes/{exp['id']}/puma/detalle", headers=auth_headers)
    r = client.get(f"/expedientes/{exp['id']}", headers=auth_headers).json()
    assert r["estado_expediente"] == "ARCHIVADO"
    assert r["caratula"] == "Pérez c/ García s/ daños"
    assert r["numero_expediente"] == "VI-00171-F-2022"

    # Si PUMA responde sin éxito, no se toca nada.
    puma_handler[0] = lambda req: httpx.Response(
        200, json={"success": False, "data": {"estado_expediente": "X"}}
    )
    client.get(f"/expedientes/{exp['id']}/puma/detalle", headers=auth_headers)
    r = client.get(f"/expedientes/{exp['id']}", headers=auth_headers).json()
    assert r["estado_expediente"] == "ARCHIVADO"


def test_detalle_puma_sin_auth(client: TestClient, puma_handler: list[Handler]) -> None:
    assert client.get("/expedientes/1/puma/detalle").status_code == 401


def test_detalle_puma_expediente_inexistente(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    r = client.get("/expedientes/999999999/puma/detalle", headers=auth_headers)
    assert r.status_code == 404
    assert r.json()["detail"] == "Expediente no encontrado"


def test_detalle_puma_usuario_sin_persona(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    exp = _crear(client, auth_headers)
    r = client.get(f"/expedientes/{exp['id']}/puma/detalle", headers=auth_headers)
    assert r.status_code == 400
    assert "persona de PUMA" in r.json()["detail"]


@pytest.mark.parametrize(("codigo_puma", "codigo_esperado"), [(403, 403), (404, 404), (500, 502)])
def test_detalle_puma_errores(
    client: TestClient,
    auth_headers: dict[str, str],
    puma_handler: list[Handler],
    codigo_puma: int,
    codigo_esperado: int,
) -> None:
    asociar_persona(client, auth_headers)
    exp = _crear(client, auth_headers)
    puma_handler[0] = lambda req: httpx.Response(codigo_puma)
    r = client.get(f"/expedientes/{exp['id']}/puma/detalle", headers=auth_headers)
    assert r.status_code == codigo_esperado
    # La URL consultada también viaja en los errores, para poder diagnosticar.
    assert "apikey=***" in r.headers["x-puma-url"]


def test_detalle_puma_sin_persona_no_manda_url(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    exp = _crear(client, auth_headers)
    r = client.get(f"/expedientes/{exp['id']}/puma/detalle", headers=auth_headers)
    assert r.status_code == 400
    assert "x-puma-url" not in r.headers


def test_x_puma_url_expuesto_por_cors(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    exp = _crear(client, auth_headers)
    r = client.get(
        f"/expedientes/{exp['id']}/puma/detalle",
        headers={**auth_headers, "Origin": "http://localhost:3000"},
    )
    assert "x-puma-url" in r.headers["access-control-expose-headers"].lower()


def test_movimientos_puma_ok(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    persona = asociar_persona(client, auth_headers)
    exp = _crear(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True, "data": [{"descripcion": "Inicio"}]})

    puma_handler[0] = handler
    r = client.get(f"/expedientes/{exp['id']}/puma/movimientos", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["data"] == [{"descripcion": "Inicio"}]
    req = vistos[0]
    assert req.url.path.endswith("/expediente/expediente")
    assert req.url.params["id_expediente"] == exp["id_expediente_puma"]
    assert req.url.params["id_persona"] == persona
    assert "expand" not in req.url.params
    assert r.headers["x-puma-url"].startswith(
        "https://puma.ejemplo.gob.ar/test-expjud-choique-expediente/"
    )


def test_movimientos_puma_sin_auth(client: TestClient, puma_handler: list[Handler]) -> None:
    assert client.get("/expedientes/1/puma/movimientos").status_code == 401


def test_movimientos_puma_expediente_inexistente(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    r = client.get("/expedientes/999999999/puma/movimientos", headers=auth_headers)
    assert r.status_code == 404


def test_movimientos_puma_usuario_sin_persona(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    exp = _crear(client, auth_headers)
    r = client.get(f"/expedientes/{exp['id']}/puma/movimientos", headers=auth_headers)
    assert r.status_code == 400


def test_movimientos_puma_error_servidor(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    exp = _crear(client, auth_headers)
    puma_handler[0] = lambda req: httpx.Response(503)
    r = client.get(f"/expedientes/{exp['id']}/puma/movimientos", headers=auth_headers)
    assert r.status_code == 502
