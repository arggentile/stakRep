"""Tests de /puma/* con el cliente PUMA reemplazado por uno con MockTransport."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.puma.client import PumaClient, get_puma_client
from tests.puma_utils import Handler, asociar_persona


def test_sin_auth(client: TestClient, puma_handler: list[Handler]) -> None:
    assert client.get("/puma/mis-expedientes").status_code == 401


def test_usuario_sin_persona_puma(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    r = client.get("/puma/mis-expedientes", headers=auth_headers)
    assert r.status_code == 400
    assert "persona de PUMA" in r.json()["detail"]


def test_mis_expedientes_usa_persona_del_usuario(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    persona = asociar_persona(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True, "data": [{"caratula": "X"}]})

    puma_handler[0] = handler
    r = client.get(
        "/puma/mis-expedientes", params={"caratula": "X", "page": 1}, headers=auth_headers
    )
    assert r.status_code == 200
    assert r.json()["data"] == [{"caratula": "X"}]
    assert vistos[0].url.params["id_persona"] == persona


def test_detalle_y_movimientos(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    paths: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        paths.append(req.url.path)
        return httpx.Response(200, json={"success": True})

    puma_handler[0] = handler
    assert client.get("/puma/expedientes/E1/detalle", headers=auth_headers).status_code == 200
    assert client.get("/puma/expedientes/E1/movimientos", headers=auth_headers).status_code == 200
    assert paths[0].endswith("/detalle-expediente")
    assert paths[1].endswith("/expediente/expediente")


def test_archivo_movimiento(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True})

    puma_handler[0] = handler
    r = client.get(
        "/puma/movimientos/M1/archivos/A1",
        params={"es_archivo_principal": "true"},
        headers=auth_headers,
    )
    assert r.status_code == 200
    assert vistos[0].url.params["es_archivo_principal"] == "1"
    assert vistos[0].url.params["id_notificacion"] == ""
    assert vistos[0].url.params["id_expediente_movimiento"] == "M1"
    assert vistos[0].url.params["id_archivo"] == "A1"
    url_puma = r.headers["x-puma-url"]
    assert "/test-expjud-choique-movimiento-archivo/" in url_puma
    assert "apikey=***" in url_puma


@pytest.mark.parametrize(
    ("codigo_puma", "codigo_esperado"),
    [(403, 403), (404, 404), (401, 502), (500, 502)],
)
def test_traduccion_de_errores(
    client: TestClient,
    auth_headers: dict[str, str],
    puma_handler: list[Handler],
    codigo_puma: int,
    codigo_esperado: int,
) -> None:
    asociar_persona(client, auth_headers)
    puma_handler[0] = lambda req: httpx.Response(codigo_puma)
    r = client.get("/puma/expedientes/E1/detalle", headers=auth_headers)
    assert r.status_code == codigo_esperado


def test_sin_configurar_devuelve_503(client: TestClient, auth_headers: dict[str, str]) -> None:
    """Cliente sin PUMA_BASE_URL/PUMA_API_KEY: no depende de lo que haya en el .env."""
    asociar_persona(client, auth_headers)
    app.dependency_overrides[get_puma_client] = lambda: PumaClient(base_url="", api_key="")
    try:
        r = client.get("/puma/mis-expedientes", headers=auth_headers)
    finally:
        app.dependency_overrides.pop(get_puma_client, None)
    assert r.status_code == 503
    assert r.json()["detail"] == "El servicio PUMA no está configurado"


def test_mis_expedientes_filtros_y_url_puma(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    """Lo que usa la pantalla /puma/mis-expedientes: carátula, página, expand y X-Puma-Url."""
    persona = asociar_persona(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True, "data": []})

    puma_handler[0] = handler
    r = client.get(
        "/puma/mis-expedientes",
        params={"caratula": "Pérez c/ García", "page": 2, "expand": "intervinientes"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    params = vistos[0].url.params
    assert params["id_persona"] == persona
    assert params["caratula"] == "Pérez c/ García"
    assert params["page"] == "2"
    assert params["expand"] == "intervinientes"
    url_puma = r.headers["x-puma-url"]
    assert "/test-expjud-choique-mis-expedientes/" in url_puma
    assert "apikey=***" in url_puma


def test_mis_expedientes_page_invalida(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    asociar_persona(client, auth_headers)
    r = client.get("/puma/mis-expedientes", params={"page": 0}, headers=auth_headers)
    assert r.status_code == 422


def test_organismos_no_necesita_persona(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    vistos: list[httpx.Request] = []
    item = {"id_organismo": "75b06766-258b-47bf-b289-af6aa89f01f8", "descripcion": "SECRETARIA"}

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True, "data": {"items": [item]}})

    puma_handler[0] = handler
    r = client.get("/puma/organismos", params={"descripcion": "secre"}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["items"] == [item]
    assert vistos[0].url.path == "/principal/api/v1/organismos"
    assert vistos[0].url.params["descripcion"] == "secre"


def test_tipos_movimiento(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    persona = asociar_persona(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(
            200, json={"success": True, "data": [{"id_tipo_movimiento": 3, "descripcion": "X"}]}
        )

    puma_handler[0] = handler
    r = client.get(
        "/puma/expedientes/E1/tipos-movimiento",
        params={"id_organismo": "ORG"},
        headers=auth_headers,
    )
    assert r.status_code == 200, r.text
    assert r.json()["data"][0]["id_tipo_movimiento"] == 3
    req = vistos[0]
    assert req.url.path == (
        "/test-expjud-choique-tipos-movimiento/expjud/api/v1/expediente-movimiento"
        "/tipos-movimientos-by-organismo"
    )
    params = dict(req.url.params)
    assert params["id_expediente"] == "E1"
    assert params["id_organismo"] == "ORG"
    assert params["rol_origen"] == "DEFENSOR"
    assert params["id_persona_creacion"] == persona
    assert params["origen_aplicacion"] == "CHOIQUE"

    # Sin organismo no se consulta.
    r = client.get("/puma/expedientes/E1/tipos-movimiento", headers=auth_headers)
    assert r.status_code == 422


def test_empleados(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(200, json={"success": True, "data": {"items": []}})

    puma_handler[0] = handler
    # No hace falta persona PUMA para buscar.
    r = client.get("/puma/empleados", params={"apellido_nombre": " perez "}, headers=auth_headers)
    assert r.status_code == 200, r.text
    assert vistos[0].url.path == "/persona/api/v1/empleados"
    params = dict(vistos[0].url.params)
    assert params["apellido_nombre"] == "perez"
    assert "numero" not in params
    assert params["apikey"] == "k"

    r = client.get("/puma/empleados", params={"numero": "1234"}, headers=auth_headers)
    assert r.status_code == 200
    assert dict(vistos[1].url.params)["numero"] == "1234"

    # Sin criterio no se consulta.
    assert client.get("/puma/empleados", headers=auth_headers).status_code == 400
    assert len(vistos) == 2


def test_organismos_habilitados(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler]
) -> None:
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(
            200, json={"success": True, "data": [{"id_organismo": "O1", "descripcion": "Sec 1"}]}
        )

    puma_handler[0] = handler
    # No hace falta persona PUMA.
    r = client.get("/puma/expedientes/E1/organismos-habilitados", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.json()["data"][0]["id_organismo"] == "O1"
    assert vistos[0].url.path == (
        "/test-expjud-choique-organismos-habilitados/expjud/api/v1/expediente-movimiento"
        "/organismos-habilitados"
    )
    assert dict(vistos[0].url.params) == {
        "id_expediente": "E1",
        "origen_aplicacion": "CHOIQUE",
        "apikey": "k",
    }
