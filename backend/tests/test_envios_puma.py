"""Tests del envío simple a PUMA y del registro `envio_puma` (requieren DB levantada)."""

import base64
import hashlib
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.config import settings
from app.db import engine
from app.firma import service as firma_service
from app.models import (
    EnvioPuma,
    Escrito,
    EstadoMovimiento,
    FirmaEscrito,
    MovimientoExpediente,
    utcnow,
)
from app.puma.client import PumaClient, PumaClienteError
from tests.puma_utils import Handler, asociar_persona

PDF = b"%PDF-1.7 firmado"
FIRMADO = ("escrito-firmado.pdf", PDF, "application/pdf")
ADJUNTO = ("anexo.txt", b"anexo", "text/plain")
ORGANISMO = str(uuid.uuid4())
CON_ACCESO = str(uuid.uuid4())


# ---------- cliente ----------


async def test_cliente_ingreso_simple_arma_url_y_body() -> None:
    pedidos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        pedidos.append(req)
        return httpx.Response(200, json={"success": True, "data": {"id": "X"}})

    puma = PumaClient(
        base_url="https://puma.ejemplo.gob.ar",
        api_key="clave-secreta",
        run_mode="prod",
        transport=httpx.MockTransport(handler),
    )
    res = await puma.ingreso_simple({"a": 1}, expand="movimiento")
    req = pedidos[0]
    assert req.method == "POST"
    assert req.url.path == (
        "/prod-expjud-choique-ingreso-simple/expjud/api/v1/expediente-movimiento/ingreso-simple"
    )
    assert dict(req.url.params) == {"expand": "movimiento", "apikey": "clave-secreta"}
    assert json.loads(req.content) == {"a": 1}
    assert res.datos["data"] == {"id": "X"}
    assert "clave-secreta" not in res.url


async def test_cliente_error_conserva_body_y_mensaje() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422, json={"success": False, "data": {"message": "Organismo inválido"}}
        )

    puma = PumaClient(
        base_url="https://puma.ejemplo.gob.ar", api_key="k", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(PumaClienteError) as info:
        await puma.ingreso_simple({})
    assert info.value.status_code == 422
    assert info.value.mensaje_puma == "Organismo inválido"
    assert info.value.respuesta["success"] is False


# ---------- endpoint ----------


@pytest.fixture
def expediente(client: TestClient, auth_headers: dict[str, str]) -> dict:
    r = client.post(
        "/expedientes", json={"id_expediente_puma": str(uuid.uuid4())}, headers=auth_headers
    )
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def movimiento_id(
    client: TestClient, auth_headers: dict[str, str], expediente: dict
) -> Iterator[str]:
    with Session(engine) as s:
        estado = EstadoMovimiento(nombre=f"estado-{uuid.uuid4().hex[:12]}")
        s.add(estado)
        s.commit()
        id_estado = estado.id
    r = client.post(
        "/movimientos-expediente",
        json={
            "id_expediente": expediente["id"],
            "id_estado": str(id_estado),
            "descripcion": "Para enviar",
            "fecha_creacion": "2026-12-14T10:00:00-03:00",
        },
        headers=auth_headers,
    )
    assert r.status_code == 201, r.text
    yield r.json()["id"]
    with Session(engine) as s:
        s.exec(delete(MovimientoExpediente).where(MovimientoExpediente.id_estado == id_estado))
        s.exec(delete(EstadoMovimiento).where(EstadoMovimiento.id == id_estado))
        s.commit()


def _form(expediente_id: int, **extra: object) -> dict:
    return {
        "id_expediente": str(expediente_id),
        "id_organismo": ORGANISMO,
        "id_organismo_con_acceso": CON_ACCESO,
        "id_tipo_movimiento": "12",
        "descripcion": "Contesta traslado",
        "pronto_despacho": "true",
        **extra,
    }


def _enviar(
    client: TestClient, headers: dict[str, str], data: dict, adjuntos: bool = True
) -> httpx.Response:
    files = [("signed_file", FIRMADO)]
    if adjuntos:
        files.append(("archivos_adjuntos", ADJUNTO))
    return client.post("/puma/envios/ingreso-simple", data=data, files=files, headers=headers)


def test_ingreso_simple_ok_registra_envio(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    persona = asociar_persona(client, auth_headers)
    vistos: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        vistos.append(req)
        return httpx.Response(
            200,
            json={
                "success": True,
                "message": "Ingresado",
                "data": {"id_expediente_movimiento": 77},
            },
        )

    puma_handler[0] = handler
    r = _enviar(client, auth_headers, _form(expediente["id"]))
    assert r.status_code == 201, r.text
    envio = r.json()
    assert r.headers["X-Envio-Puma"] == envio["id"]
    assert envio["estado"] == "enviado"
    assert envio["operacion"] == "ingreso-simple"
    assert envio["mensaje"] == "Ingresado"
    assert envio["status_code"] == 200
    assert envio["id_expediente"] == expediente["id"]
    assert envio["id_expediente_puma"] == expediente["id_expediente_puma"]
    assert envio["finalizado_at"] is not None
    assert envio["id_puma"] == "77"

    body = json.loads(vistos[0].content)
    assert body["origen_aplicacion"] == "CHOIQUE"
    mov = body["ExpedienteMovimiento"]
    assert base64.b64decode(mov.pop("Archivo")["contenido"]) == PDF
    assert mov == {
        "id_transaccion": envio["id"],  # sin movimiento local: el id del envío
        "rol_origen": "DEFENSOR",
        "id_expediente": expediente["id_expediente_puma"],
        "id_organismo": ORGANISMO,
        "id_organismo_con_acceso": CON_ACCESO,
        "id_persona_creacion": persona,
        "descripcion": "Contesta traslado",
        "id_tipo_movimiento": "12",
        "pronto_despacho": True,
    }
    assert len(body["ArchivosAdjuntos"]) == 1
    # Sin firmantes: firma el usuario.
    assert body["ExpedienteMovimientoFirmante"] == [{"id_persona": persona}]

    # El registro guarda el body sin el contenido de los archivos (como el Yii), y su huella.
    assert envio["datos"]["ExpedienteMovimiento"]["Archivo"] is None
    assert envio["datos"]["ArchivosAdjuntos"] is None
    assert envio["datos"]["ExpedienteMovimiento"]["id_organismo"] == ORGANISMO
    assert envio["archivos"][0]["sha256"] == hashlib.sha256(PDF).hexdigest()
    assert [a["campo"] for a in envio["archivos"]] == ["Archivo", "ArchivosAdjuntos"]

    r = client.get(f"/puma/envios/{envio['id']}", headers=auth_headers)
    assert r.status_code == 200
    r = client.get("/puma/envios", params={"id_expediente": expediente["id"]}, headers=auth_headers)
    assert r.headers["X-Total-Count"] == "1"
    assert r.json()[0]["id"] == envio["id"]


def test_ingreso_simple_firmantes(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    asociar_persona(client, auth_headers)
    firmantes = [str(uuid.uuid4()), str(uuid.uuid4())]
    cuerpos: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        cuerpos.append(json.loads(req.content))
        return httpx.Response(200, json={"success": True})

    puma_handler[0] = handler
    r = _enviar(client, auth_headers, _form(expediente["id"], id_persona_puma=firmantes), False)
    assert r.status_code == 201, r.text
    assert cuerpos[0]["ExpedienteMovimientoFirmante"] == [{"id_persona": f} for f in firmantes]
    assert cuerpos[0]["ArchivosAdjuntos"] == []


def test_ingreso_simple_rechazado_queda_registrado(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    asociar_persona(client, auth_headers)
    puma_handler[0] = lambda req: httpx.Response(
        422, json={"success": False, "data": {"message": "Tipo de escrito inexistente"}}
    )
    r = _enviar(client, auth_headers, _form(expediente["id"]))
    assert r.status_code == 422
    assert r.json()["detail"] == "Puma: Tipo de escrito inexistente"
    with Session(engine) as s:
        envio = s.get(EnvioPuma, uuid.UUID(r.headers["X-Envio-Puma"]))
        assert envio is not None
        assert envio.estado == "error"
        assert envio.status_code == 422
        assert envio.mensaje == "Tipo de escrito inexistente"
        assert envio.respuesta == {
            "success": False,
            "data": {"message": "Tipo de escrito inexistente"},
        }


def test_ingreso_simple_success_false_con_200(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    asociar_persona(client, auth_headers)
    puma_handler[0] = lambda req: httpx.Response(
        200, json={"success": False, "data": {"message": "Expediente archivado"}}
    )
    r = _enviar(client, auth_headers, _form(expediente["id"]))
    assert r.status_code == 422
    assert r.json()["detail"] == "Puma: Expediente archivado"


def test_ingreso_simple_puma_caido(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    asociar_persona(client, auth_headers)

    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sin red")

    puma_handler[0] = handler
    r = _enviar(client, auth_headers, _form(expediente["id"]))
    assert r.status_code == 502
    with Session(engine) as s:
        envio = s.get(EnvioPuma, uuid.UUID(r.headers["X-Envio-Puma"]))
        assert envio is not None
        assert envio.estado == "error"
        assert envio.status_code is None


def test_ingreso_simple_movimiento_no_se_reenvia(
    client: TestClient,
    auth_headers: dict[str, str],
    puma_handler: list[Handler],
    expediente: dict,
    movimiento_id: str,
) -> None:
    asociar_persona(client, auth_headers)
    cuerpos: list[dict] = []
    respuestas = [httpx.Response(500, json={}), httpx.Response(200, json={"success": True})]

    def handler(req: httpx.Request) -> httpx.Response:
        cuerpos.append(json.loads(req.content))
        return respuestas.pop(0)

    puma_handler[0] = handler
    form = _form(expediente["id"], id_movimiento=movimiento_id, descripcion="")
    assert _enviar(client, auth_headers, form).status_code == 502
    # Un envío fallido se puede reintentar, con la misma transacción.
    r = _enviar(client, auth_headers, form)
    assert r.status_code == 201, r.text
    assert r.json()["id_movimiento"] == movimiento_id
    for cuerpo in cuerpos:
        assert cuerpo["ExpedienteMovimiento"]["id_transaccion"] == movimiento_id
        # Sin descripción: la del movimiento.
        assert cuerpo["ExpedienteMovimiento"]["descripcion"] == "Para enviar"
    assert _enviar(client, auth_headers, form).status_code == 409


def test_ingreso_simple_validaciones(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    llamados: list[httpx.Request] = []
    puma_handler[0] = lambda req: llamados.append(req) or httpx.Response(200, json={})

    # Sin persona PUMA
    assert _enviar(client, auth_headers, _form(expediente["id"])).status_code == 400
    asociar_persona(client, auth_headers)

    r = client.post(
        "/puma/envios/ingreso-simple",
        data=_form(expediente["id"]),
        files={"signed_file": ("x.pdf", b"no soy pdf", "application/pdf")},
        headers=auth_headers,
    )
    assert r.status_code == 400
    assert "PDF" in r.json()["detail"]

    r = _enviar(client, auth_headers, _form(expediente["id"], id_tipo_movimiento="  "))
    assert r.status_code == 422
    assert r.json()["detail"] == "Elegí un tipo de escrito"

    # Sin organismo con acceso y sin secretaría en el expediente.
    r = _enviar(client, auth_headers, _form(expediente["id"], id_organismo_con_acceso=""))
    assert r.status_code == 422
    assert "organismo con acceso" in r.json()["detail"]

    assert _enviar(client, auth_headers, _form(999999999)).status_code == 404
    r = _enviar(client, auth_headers, _form(expediente["id"], id_movimiento=str(uuid.uuid4())))
    assert r.status_code == 404
    assert llamados == []  # nada llegó a PUMA ni se registró


def test_envios_sin_auth(client: TestClient) -> None:
    assert client.get("/puma/envios").status_code == 401
    assert client.post("/puma/envios/ingreso-simple").status_code == 401


def test_ingreso_simple_con_pdf_del_escrito_y_adjuntos_guardados(
    client: TestClient,
    auth_headers: dict[str, str],
    puma_handler: list[Handler],
    expediente: dict,
    movimiento_id: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "ESCRITOS_DIR", str(tmp_path / "escritos"))
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))
    asociar_persona(client, auth_headers)
    user_id = client.get("/auth/me", headers=auth_headers).json()["id"]
    firmado = b"%PDF-1.7 firmado por el firmador"
    with Session(engine) as s:
        escrito = Escrito(
            user_id=user_id,
            tipo="nota",
            asunto="Informe",
            destinatario="Juzgado",
            referencia=f"ESC-T-{uuid.uuid4().hex[:6]}",
            estado="finalizado",
            finalizado_at=utcnow(),
        )
        s.add(escrito)
        s.commit()
        firma = FirmaEscrito(
            escrito_id=escrito.id, user_id=user_id, archivo="f1.pdf", sha256="0" * 64, tamanio=1
        )
        s.add(firma)
        movimiento = s.get(MovimientoExpediente, uuid.UUID(movimiento_id))
        assert movimiento is not None
        movimiento.id_escrito = escrito.id
        s.add(movimiento)
        s.commit()
        ruta = firma_service.ruta_firma(firma)
        escrito_id = escrito.id
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(firmado)

    adjunto = client.post(
        f"/movimientos-expediente/{movimiento_id}/adjuntos",
        files={"file": ("pericia.pdf", b"%PDF-1.4 pericia", "application/pdf")},
        headers=auth_headers,
    ).json()

    cuerpos: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        cuerpos.append(json.loads(req.content))
        return httpx.Response(200, json={"success": True})

    puma_handler[0] = handler
    form = _form(expediente["id"], id_movimiento=movimiento_id, id_adjunto=[adjunto["id"]])
    r = client.post("/puma/envios/ingreso-simple", data=form, headers=auth_headers)
    assert r.status_code == 201, r.text
    archivo = cuerpos[0]["ExpedienteMovimiento"]["Archivo"]
    assert base64.b64decode(archivo["contenido"]) == firmado
    assert archivo["nombre"].endswith("(firmado).pdf")
    [adj] = cuerpos[0]["ArchivosAdjuntos"]
    assert adj["nombre"] == "pericia.pdf"
    assert r.json()["id_escrito"] == escrito_id
    with Session(engine) as s:  # para que el fixture pueda borrar el movimiento
        movimiento = s.get(MovimientoExpediente, uuid.UUID(movimiento_id))
        movimiento.id_escrito = None
        s.add(movimiento)
        s.commit()


def test_ingreso_simple_sin_pdf_ni_escrito_firmado(
    client: TestClient, auth_headers: dict[str, str], puma_handler: list[Handler], expediente: dict
) -> None:
    asociar_persona(client, auth_headers)
    r = client.post(
        "/puma/envios/ingreso-simple", data=_form(expediente["id"]), headers=auth_headers
    )
    assert r.status_code == 422
    assert "archivo firmado" in r.json()["detail"]
    # Un adjunto que no es del expediente ni del movimiento no se puede mandar.
    r = _enviar(client, auth_headers, _form(expediente["id"], id_adjunto=[999999999]))
    assert r.status_code == 404
