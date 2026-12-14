"""Tests del cliente PUMA con httpx.MockTransport (sin red)."""

import logging
import uuid
from collections.abc import Callable

import httpx
import pytest

from app.puma.client import (
    PumaClient,
    PumaClienteError,
    PumaConfigError,
    PumaServidorError,
    PumaValidacionError,
)

BASE = "https://puma.ejemplo.gob.ar"
PERSONA = str(uuid.uuid4())


def _cliente(
    handler: Callable[[httpx.Request], httpx.Response],
    run_mode: str = "local",
    **kw: str,
) -> PumaClient:
    return PumaClient(
        base_url=kw.get("base_url", BASE),
        api_key=kw.get("api_key", "clave-secreta"),
        run_mode=run_mode,
        transport=httpx.MockTransport(handler),
    )


def _capturar() -> tuple[list[httpx.Request], Callable[[httpx.Request], httpx.Response]]:
    pedidos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        pedidos.append(req)
        return httpx.Response(200, json={"success": True, "data": []})

    return pedidos, handler


def test_rechaza_base_url_sin_https() -> None:
    with pytest.raises(ValueError, match="https"):
        PumaClient(base_url="http://puma.ejemplo", api_key="k")


def test_rechaza_run_mode_invalido() -> None:
    with pytest.raises(ValueError, match="PUMA_RUN_MODE"):
        PumaClient(base_url=BASE, api_key="k", run_mode="staging")


async def test_detalle_expediente_arma_url_y_params() -> None:
    pedidos, handler = _capturar()
    res = await _cliente(handler).detalle_expediente("EXP-1", PERSONA, expand="intervinientes")
    assert res.datos == {"success": True, "data": []}
    assert res.url.startswith(
        f"{BASE}/test-expjud-choique-detalle-expediente/expjud/api/v1/expediente/detalle-expediente?"
    )
    assert "apikey=***" in res.url
    assert "clave-secreta" not in res.url
    req = pedidos[0]
    assert req.method == "GET"
    assert req.url.path == (
        "/test-expjud-choique-detalle-expediente/expjud/api/v1/expediente/detalle-expediente"
    )
    assert dict(req.url.params) == {
        "id_persona": PERSONA,
        "id_expediente": "EXP-1",
        "expand": "intervinientes",
        "apikey": "clave-secreta",
    }


async def test_prefijo_prod() -> None:
    pedidos, handler = _capturar()
    await _cliente(handler, run_mode="prod").movimientos_expediente("EXP-1", PERSONA)
    assert pedidos[0].url.path == (
        "/prod-expjud-choique-expediente/expjud/api/v1/expediente/expediente"
    )
    assert "expand" not in pedidos[0].url.params


async def test_archivo_movimiento_booleano_y_notificacion_vacia() -> None:
    pedidos, handler = _capturar()
    c = _cliente(handler)
    await c.archivo_movimiento("MOV-1", PERSONA, "ARCH-1", es_archivo_principal=True)
    await c.archivo_movimiento("MOV-1", PERSONA, "ARCH-1", False, id_notificacion="N-9")
    p1, p2 = (dict(r.url.params) for r in pedidos)
    assert p1["es_archivo_principal"] == "1"
    assert p1["id_notificacion"] == ""
    assert p2["es_archivo_principal"] == "0"
    assert p2["id_notificacion"] == "N-9"
    assert pedidos[0].url.path.endswith("/expediente/movimiento-archivo")


async def test_mis_expedientes_codifica_caratula() -> None:
    pedidos, handler = _capturar()
    await _cliente(handler).mis_expedientes(PERSONA, caratula="Pérez c/ García & otros", page=2)
    params = pedidos[0].url.params
    assert params["caratula"] == "Pérez c/ García & otros"
    assert params["page"] == "2"


async def test_id_persona_invalido() -> None:
    _, handler = _capturar()
    with pytest.raises(PumaValidacionError, match="id_persona"):
        await _cliente(handler).mis_expedientes("no-uuid")


async def test_id_expediente_vacio() -> None:
    _, handler = _capturar()
    with pytest.raises(PumaValidacionError, match="id_expediente"):
        await _cliente(handler).detalle_expediente("", PERSONA)


async def test_sin_configurar() -> None:
    _, handler = _capturar()
    with pytest.raises(PumaConfigError):
        await _cliente(handler, api_key="").mis_expedientes(PERSONA)


@pytest.mark.parametrize("codigo", [400, 403, 404])
async def test_error_4xx(codigo: int) -> None:
    c = _cliente(lambda req: httpx.Response(codigo))
    with pytest.raises(PumaClienteError) as exc:
        await c.mis_expedientes(PERSONA)
    assert exc.value.status_code == codigo


async def test_error_5xx() -> None:
    c = _cliente(lambda req: httpx.Response(503))
    with pytest.raises(PumaServidorError, match="503") as exc:
        await c.mis_expedientes(PERSONA)
    assert exc.value.url is not None
    assert "apikey=***" in exc.value.url
    assert "clave-secreta" not in exc.value.url


async def test_error_de_validacion_sin_url() -> None:
    _, handler = _capturar()
    with pytest.raises(PumaValidacionError) as exc:
        await _cliente(handler).mis_expedientes("no-uuid")
    assert exc.value.url is None


async def test_timeout() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=req)

    with pytest.raises(PumaServidorError, match="a tiempo"):
        await _cliente(handler).mis_expedientes(PERSONA)


async def test_respuesta_no_json() -> None:
    c = _cliente(lambda req: httpx.Response(200, text="<html>gateway</html>"))
    with pytest.raises(PumaServidorError, match="JSON"):
        await c.mis_expedientes(PERSONA)


async def test_no_loguea_apikey(caplog: pytest.LogCaptureFixture) -> None:
    _, handler = _capturar()
    with caplog.at_level(logging.DEBUG):
        await _cliente(handler).mis_expedientes(PERSONA)
    assert "clave-secreta" not in caplog.text
    assert "apikey=***" in caplog.text  # la línea de httpx sigue, pero enmascarada


ORGANISMOS = "https://puma.ejemplo.gob.ar/principal/api/v1/organismos"


async def test_organismos_url_y_parametros() -> None:
    pedidos, handler = _capturar()
    cliente = PumaClient(
        base_url=BASE,
        api_key="k",
        organismos_url=ORGANISMOS,
        transport=httpx.MockTransport(handler),
    )
    r = await cliente.organismos("  secretaria ", page=2)
    url = pedidos[0].url
    assert str(url.copy_with(query=None)) == ORGANISMOS
    assert url.params["descripcion"] == "secretaria"
    assert url.params["page"] == "2"
    assert "apikey=***" in r.url


async def test_organismos_sin_descripcion_no_manda_el_parametro() -> None:
    pedidos, handler = _capturar()
    cliente = PumaClient(
        base_url=BASE,
        api_key="k",
        organismos_url=ORGANISMOS,
        transport=httpx.MockTransport(handler),
    )
    await cliente.organismos("   ")
    assert "descripcion" not in pedidos[0].url.params


async def test_organismos_sin_configurar() -> None:
    _, handler = _capturar()
    with pytest.raises(PumaConfigError):
        await _cliente(handler).organismos("x")


def test_organismos_url_sin_https() -> None:
    with pytest.raises(ValueError, match="PUMA_ORGANISMOS_URL"):
        PumaClient(base_url=BASE, api_key="k", organismos_url="http://172.16.100.94/x")


def test_empleados_url_sin_https() -> None:
    with pytest.raises(ValueError, match="PUMA_EMPLEADOS_URL"):
        PumaClient(base_url=BASE, api_key="k", empleados_url="http://172.16.100.94/x")


async def test_empleados_sin_configurar() -> None:
    _, handler = _capturar()
    with pytest.raises(PumaConfigError):
        await _cliente(handler).empleados("perez")
