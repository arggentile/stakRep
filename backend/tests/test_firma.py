"""Tests de la firma digital de PDFs (port de syncfirma). Requieren la DB levantada.

ONLYOFFICE se reemplaza por un convertidor falso que devuelve un PDF mínimo.
"""

import base64
import hashlib
import hmac
import json
import uuid
from collections.abc import Iterator
from datetime import timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jose import jwt
from sqlmodel import Session, delete, select

from app.auth import create_access_token
from app.config import settings
from app.db import engine
from app.firma import limite, tokens
from app.main import app
from app.models import (
    CarpetaFirma,
    CarpetaFirmaDocumento,
    Escrito,
    EscritoEvento,
    FirmaEscrito,
    FirmaLimite,
    utcnow,
)
from app.onlyoffice import service as escritos_service
from app.onlyoffice.client import get_client

PDF_BASE = b"%PDF-1.4\n% pdf de prueba\n%%EOF\n"
PDF_FIRMADO = b"%PDF-1.4\n<< /Type /Sig /ByteRange [0 10 20 30] >>\n%%EOF\n"
CERT = {
    "X-Certificate-CN": "PEREZ Juan",
    "X-Certificate-Serial": "0A1B2C",
    "X-Certificate-Issuer": "CN=AC Prueba",
    "X-Certificate-Fingerprint": "ab:cd:ef",
}


class ConvertidorFalso:
    def __init__(self) -> None:
        self.llamadas = 0

    async def convertir(self, ruta: str, entrada: str, salida: str) -> bytes:
        assert (entrada, salida) == ("docx", "pdf")
        self.llamadas += 1
        return PDF_BASE


@pytest.fixture
def convertidor() -> Iterator[ConvertidorFalso]:
    falso = ConvertidorFalso()
    app.dependency_overrides[get_client] = lambda: falso
    yield falso
    app.dependency_overrides.pop(get_client, None)


def _pem_rsa() -> bytes:
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return clave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


@pytest.fixture(scope="session")
def clave_rsa(tmp_path_factory: pytest.TempPathFactory) -> str:
    """Clave RSA de prueba: los tests nunca usan la clave real del firmador."""
    ruta = tmp_path_factory.mktemp("firma") / "test-private.pem"
    ruta.write_bytes(_pem_rsa())
    return str(ruta)


@pytest.fixture(autouse=True, params=["hs256", "rs256"])
def modo(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, clave_rsa: str) -> str:
    """Cada test corre con tokens HS256 (sin archivo) y RS256 (.cp-sign del firmador PJRN)."""
    monkeypatch.setattr(
        settings, "FIRMA_RSA_CLAVE_PRIVADA", clave_rsa if request.param == "rs256" else ""
    )
    monkeypatch.setattr(settings, "FIRMA_RSA_KID", "test-kid")
    monkeypatch.setattr(settings, "FIRMA_RSA_EMISOR", "firma-backend-test")
    return request.param


@pytest.fixture(autouse=True)
def _sin_limite(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """El rate limit (10/min por IP) lo comparten todos los tests: se sube y se prueba aparte.
    Las filas de firma_limite son upserts de Core: hay que borrarlas a mano."""
    monkeypatch.setattr(settings, "FIRMA_LIMITE_PEDIDOS", 100_000)
    yield
    with Session(engine) as s:
        s.exec(delete(FirmaLimite).where(FirmaLimite.clave == limite.clave_ip("testclient")))
        s.commit()


def _user_id(client: TestClient, headers: dict[str, str]) -> int:
    return client.get("/auth/me", headers=headers).json()["id"]


def _escrito(client: TestClient, headers: dict[str, str], estado: str = "finalizado") -> int:
    """Escrito con su .docx en disco (el contenido no importa: la conversión es falsa)."""
    with Session(engine) as s:
        esc = Escrito(
            user_id=_user_id(client, headers),
            tipo="nota",
            asunto="Pedido de informe",
            destinatario="Juzgado",
            referencia=f"ESC-T-{uuid.uuid4().hex[:6]}",
            estado=estado,
            finalizado_at=utcnow() if estado == "finalizado" else None,
        )
        s.add(esc)
        s.commit()
        ruta = escritos_service.ruta_archivo(esc)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(b"PK\x03\x04docx")
        return esc.id  # type: ignore[return-value]


def _crear_carpeta(client: TestClient, headers: dict[str, str], ids: list[int]) -> dict:
    r = client.post("/firma/carpetas", json={"escrito_ids": ids}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _subir(client: TestClient, carpeta_id: str, token: str, pdfs: list[dict], **headers: str):
    return client.post(
        "/sync-firma/guardar-firmados",
        json={"Carpeta": {"id": carpeta_id, "pdfs": pdfs}},
        headers={**_bearer(token), **headers},
    )


def _firmado(escrito_id: int, contenido: bytes = PDF_FIRMADO) -> dict:
    return {"id": str(escrito_id), "arch": base64.b64encode(contenido).decode()}


# ---------- flujo completo ----------


def test_flujo_completo(client, auth_headers, convertidor):
    e1, e2 = _escrito(client, auth_headers), _escrito(client, auth_headers)
    creada = _crear_carpeta(client, auth_headers, [e1, e2])
    carpeta_id, token = creada["carpeta"]["id"], creada["token"]
    assert creada["carpeta"]["estado"] == "pendiente"
    assert [d["estado"] for d in creada["carpeta"]["documentos"]] == ["pendiente", "pendiente"]
    assert creada["api_url"] == settings.FIRMA_API_URL
    assert convertidor.llamadas == 2

    # El firmador baja los PDF
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": carpeta_id}},
        headers=_bearer(token),
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert {d["id"] for d in data} == {str(e1), str(e2)}
    assert base64.b64decode(data[0]["arch"]) == PDF_BASE
    assert "X-Rate-Limit-Remaining" in r.headers

    # Sube uno firmado bien y otro que no es PDF: éxito parcial -> 200
    r = _subir(client, carpeta_id, token, [_firmado(e1), _firmado(e2, b"no soy un pdf")], **CERT)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["success"] is True
    assert cuerpo["processed_count"] == 1 and cuerpo["total_count"] == 2
    assert cuerpo["documents"][str(e1)]["status"] == "success"
    assert cuerpo["documents"][str(e2)]["status"] == "error"
    assert cuerpo["carpeta_status"] == "completed"

    with Session(engine) as s:
        firma = s.exec(select(FirmaEscrito).where(FirmaEscrito.escrito_id == e1)).one()
        assert firma.certificado_cn == "PEREZ Juan"
        assert firma.tamanio == len(PDF_FIRMADO)
        carpeta = s.get(CarpetaFirma, uuid.UUID(carpeta_id))
        assert carpeta.certificado_huella == "ab:cd:ef"
        doc2 = s.exec(
            select(CarpetaFirmaDocumento).where(CarpetaFirmaDocumento.escrito_id == e2)
        ).one()
        assert doc2.estado == "error" and "no es un PDF" in doc2.error
        eventos = [
            ev.detalle for ev in s.exec(select(EscritoEvento).where(EscritoEvento.escrito_id == e1))
        ]
        assert any("Firmado digitalmente (CN=PEREZ Juan" in d for d in eventos)
        # El escrito finalizado no se tocó
        assert s.get(Escrito, e1).estado == "finalizado"

    # La pantalla lo ve firmado y puede bajar el PDF
    lista = {e["id"]: e for e in client.get("/firma/escritos", headers=auth_headers).json()}
    assert lista[e1]["firmas"] == 1 and lista[e1]["ultima_firma_cn"] == "PEREZ Juan"
    assert lista[e2]["firmas"] == 0
    r = client.get(f"/firma/escritos/{e1}/pdf", headers=auth_headers)
    assert r.status_code == 200 and r.content == PDF_FIRMADO
    assert "firmado" in r.headers["content-disposition"]
    assert client.get(f"/firma/escritos/{e2}/pdf", headers=auth_headers).status_code == 404
    r = client.get(f"/firma/escritos/{e2}/pdf?original=true", headers=auth_headers)
    assert r.content == PDF_BASE

    # Finalizar revoca el token
    r = client.post(
        "/sync-firma/finalice-firma", json={"Carpeta": {"id": carpeta_id}}, headers=_bearer(token)
    )
    assert r.status_code == 200 and r.content == b""
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": carpeta_id}},
        headers=_bearer(token),
    )
    assert r.status_code == 403


def test_firma_sucesiva_usa_el_ultimo_pdf_firmado(client, auth_headers, convertidor):
    e = _escrito(client, auth_headers)
    c1 = _crear_carpeta(client, auth_headers, [e])
    assert _subir(client, c1["carpeta"]["id"], c1["token"], [_firmado(e)]).status_code == 200

    c2 = _crear_carpeta(client, auth_headers, [e])
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": c2["carpeta"]["id"]}},
        headers=_bearer(c2["token"]),
    )
    assert base64.b64decode(r.json()["data"][0]["arch"]) == PDF_FIRMADO
    assert convertidor.llamadas == 1  # el PDF base se generó una sola vez


def test_formulario_estilo_php(client, auth_headers, convertidor):
    e = _escrito(client, auth_headers)
    c = _crear_carpeta(client, auth_headers, [e])
    r = client.post(
        "/sync-firma/guardar-firmados",
        data={
            "Carpeta[id]": c["carpeta"]["id"],
            "Carpeta[pdfs][0][id]": str(e),
            "Carpeta[pdfs][0][arch]": base64.b64encode(PDF_FIRMADO).decode(),
        },
        headers=_bearer(c["token"]),
    )
    assert r.status_code == 200, r.text
    assert r.json()["processed_count"] == 1


# ---------- validaciones al crear ----------


def test_no_firma_borradores(client, auth_headers, convertidor):
    e = _escrito(client, auth_headers, estado="borrador")
    r = client.post("/firma/carpetas", json={"escrito_ids": [e]}, headers=auth_headers)
    assert r.status_code == 409
    assert "no está finalizado" in r.json()["detail"]


def test_escrito_ajeno_es_404(client, auth_headers, convertidor):
    otro = client.post(
        "/auth/register",
        json={
            "email": f"o-{uuid.uuid4().hex[:8]}@example.com",
            "name": "O",
            "password": "password123",
        },
    ).json()["access_token"]
    e = _escrito(client, _bearer(otro))
    r = client.post("/firma/carpetas", json={"escrito_ids": [e]}, headers=auth_headers)
    assert r.status_code == 404


def test_escrito_en_carpeta_pendiente_es_409(client, auth_headers, convertidor):
    e = _escrito(client, auth_headers)
    _crear_carpeta(client, auth_headers, [e])
    r = client.post("/firma/carpetas", json={"escrito_ids": [e]}, headers=auth_headers)
    assert r.status_code == 409
    lista = client.get("/firma/escritos", headers=auth_headers).json()
    assert next(x for x in lista if x["id"] == e)["carpeta_pendiente"] is not None


def test_lista_vacia_es_422(client, auth_headers, convertidor):
    r = client.post("/firma/carpetas", json={"escrito_ids": []}, headers=auth_headers)
    assert r.status_code == 422


# ---------- validaciones del token ----------


def test_sin_token_o_token_de_login_es_401(client, auth_headers, convertidor):
    e = _escrito(client, auth_headers)
    c = _crear_carpeta(client, auth_headers, [e])
    cuerpo = {"Carpeta": {"id": c["carpeta"]["id"]}}
    assert client.post("/sync-firma/recuperar-a-firmar", json=cuerpo).status_code == 401
    # El token de login de la app no sirve: otro secreto y sin audiencia "syncfirma"
    r = client.post("/sync-firma/recuperar-a-firmar", json=cuerpo, headers=auth_headers)
    assert r.status_code == 401
    # Token estático (los aceptaba Yii con deprecación): rechazado
    r = client.post("/sync-firma/recuperar-a-firmar", json=cuerpo, headers=_bearer("abc123"))
    assert r.status_code == 401


def test_token_de_otra_carpeta_es_403(client, auth_headers, convertidor):
    c1 = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    c2 = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": c2["carpeta"]["id"]}},
        headers=_bearer(c1["token"]),
    )
    assert r.status_code == 403


def test_token_de_otro_usuario_es_403(client, auth_headers, convertidor):
    c = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    carpeta_id = uuid.UUID(c["carpeta"]["id"])
    with Session(engine) as s:
        vence = s.get(CarpetaFirma, carpeta_id).expires_at
    ajeno = tokens.emitir(999_999, carpeta_id, vence)
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": str(carpeta_id)}},
        headers=_bearer(ajeno.token),
    )
    assert r.status_code == 403


def test_reemitir_invalida_el_token_anterior(client, auth_headers, convertidor):
    c = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    carpeta_id = c["carpeta"]["id"]
    r = client.post(f"/firma/carpetas/{carpeta_id}/token", headers=auth_headers)
    assert r.status_code == 200
    nuevo = r.json()["token"]
    cuerpo = {"Carpeta": {"id": carpeta_id}}
    viejo = client.post("/sync-firma/recuperar-a-firmar", json=cuerpo, headers=_bearer(c["token"]))
    assert viejo.status_code == 403
    ok = client.post("/sync-firma/recuperar-a-firmar", json=cuerpo, headers=_bearer(nuevo))
    assert ok.status_code == 200


def test_carpeta_cancelada_o_vencida_es_404(client, auth_headers, convertidor):
    c1 = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    r = client.post(f"/firma/carpetas/{c1['carpeta']['id']}/cancelar", headers=auth_headers)
    assert r.status_code == 200 and r.json()["estado"] == "cancelada"
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": c1["carpeta"]["id"]}},
        headers=_bearer(c1["token"]),
    )
    assert r.status_code == 404

    c2 = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    with Session(engine) as s:
        carpeta = s.get(CarpetaFirma, uuid.UUID(c2["carpeta"]["id"]))
        carpeta.expires_at = utcnow() - timedelta(minutes=1)
        s.add(carpeta)
        s.commit()
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": c2["carpeta"]["id"]}},
        headers=_bearer(c2["token"]),
    )
    assert r.status_code == 404
    r = client.get(f"/firma/carpetas/{c2['carpeta']['id']}", headers=auth_headers)
    assert r.json()["estado"] == "expirada"


# ---------- guardar-firmados ----------


def test_todo_falla_es_400(client, auth_headers, convertidor):
    e = _escrito(client, auth_headers)
    c = _crear_carpeta(client, auth_headers, [e])
    sin_firma = _firmado(e, PDF_BASE)  # PDF válido pero sin /ByteRange
    ajeno = {"id": "999999", "arch": base64.b64encode(PDF_FIRMADO).decode()}
    r = _subir(client, c["carpeta"]["id"], c["token"], [sin_firma, ajeno])
    assert r.status_code == 400
    cuerpo = r.json()
    assert cuerpo["success"] is False and cuerpo["carpeta_status"] == "pending"
    assert "no tiene ninguna firma" in cuerpo["documents"][str(e)]["error"]
    assert "no pertenece" in cuerpo["documents"]["999999"]["error"]


def test_falta_pdfs_es_400(client, auth_headers, convertidor):
    c = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    r = _subir(client, c["carpeta"]["id"], c["token"], [])
    assert r.status_code == 400


# ---------- rate limit ----------


def test_rate_limit(monkeypatch):
    monkeypatch.setattr(settings, "FIRMA_LIMITE_PEDIDOS", 2)
    monkeypatch.setattr(settings, "FIRMA_LIMITE_VENTANA_SEG", 60)
    clave = f"test:{uuid.uuid4().hex}"
    ahora = utcnow()
    try:
        assert limite.consumir(clave, ahora).restantes == 1
        assert limite.consumir(clave, ahora).restantes == 0
        assert limite.consumir(clave, ahora).restantes == -1
        # Pasada la ventana, vuelve a arrancar
        assert limite.consumir(clave, ahora + timedelta(seconds=61)).restantes == 1
    finally:
        with Session(engine) as s:
            s.exec(delete(FirmaLimite).where(FirmaLimite.clave == clave))
            s.commit()


def test_rate_limit_devuelve_429(client, monkeypatch):
    monkeypatch.setattr(settings, "FIRMA_LIMITE_PEDIDOS", 1)
    cuerpo = {"Carpeta": {"id": str(uuid.uuid4())}}
    client.post("/sync-firma/recuperar-a-firmar", json=cuerpo)
    r = client.post("/sync-firma/recuperar-a-firmar", json=cuerpo)
    assert r.status_code == 429
    assert "Retry-After" in r.headers


def test_login_token_no_es_token_de_firma():
    with pytest.raises(tokens.TokenFirmaError):
        tokens.validar(create_access_token(1))


# ---------- .cp-sign v3 (firmador PJRN) ----------


def test_archivo_cp_sign_v3(client, auth_headers, convertidor, modo, clave_rsa):
    c = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    if modo == "hs256":
        assert c["archivo_firma"] is None and c["archivo_nombre"] is None
        return
    carpeta_id = c["carpeta"]["id"]
    assert c["archivo_nombre"] == f"firma-{carpeta_id}.cp-sign"
    archivo = json.loads(c["archivo_firma"])
    assert archivo == {"version": 3, "request_token": c["token"]}

    # Lo que valida el firmador: RS256, kid, emisor, audiencia y los claims que usa.
    token = archivo["request_token"]
    assert jwt.get_unverified_header(token) == {"alg": "RS256", "kid": "test-kid", "typ": "JWT"}
    _, publica = tokens._claves_rsa(clave_rsa)
    claims = jwt.decode(
        token,
        publica,
        algorithms=["RS256"],
        audience="firmadigital-desktop",
        issuer="firma-backend-test",
    )
    assert claims["uuid"] == carpeta_id
    assert claims["sub"] == str(_user_id(client, auth_headers))
    assert claims["api_base_url"] == settings.FIRMA_API_URL.rstrip("/") + "/sync-firma"
    assert claims["user_display"]
    assert claims["exp"] > claims["iat"]

    # El firmador usa el mismo token como Bearer.
    r = client.post(
        "/sync-firma/recuperar-a-firmar",
        json={"Carpeta": {"id": carpeta_id}},
        headers=_bearer(token),
    )
    assert r.status_code == 200
    assert r.json()["data"][0]["nombre_archivo"].endswith(".pdf")


def _claims_rsa(cid: str, user_id: int, **extra) -> dict:
    ahora = int(utcnow().timestamp())
    return {
        "uuid": cid,
        "sub": str(user_id),
        "jti": str(uuid.uuid4()),
        "iat": ahora,
        "exp": ahora + 3600,
        "iss": "firma-backend-test",
        "aud": "firmadigital-desktop",
        **extra,
    }


def test_rs256_con_otra_clave_o_emisor_es_401(client, auth_headers, convertidor, modo, clave_rsa):
    if modo != "rs256":
        pytest.skip("solo RS256")
    c = _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])
    claims = _claims_rsa(c["carpeta"]["id"], _user_id(client, auth_headers))
    privada, publica = tokens._claves_rsa(clave_rsa)
    falsos = [
        # firmado con otra clave
        jwt.encode(claims, _pem_rsa().decode(), algorithm="RS256", headers={"kid": "test-kid"}),
        # emisor o audiencia equivocados
        jwt.encode({**claims, "iss": "otro"}, privada, algorithm="RS256"),
        jwt.encode({**claims, "aud": "syncfirma"}, privada, algorithm="RS256"),
        # sin uuid de carpeta
        jwt.encode({k: v for k, v in claims.items() if k != "uuid"}, privada, algorithm="RS256"),
    ]
    for falso in falsos:
        r = client.post(
            "/sync-firma/recuperar-a-firmar",
            json={"Carpeta": {"id": c["carpeta"]["id"]}},
            headers=_bearer(falso),
        )
        assert r.status_code == 401, falso


def test_rs256_sin_clave_configurada_es_401(client, auth_headers, convertidor, modo, clave_rsa):
    """Un RS256 no se acepta si el backend no está en modo RSA (ni se valida con HMAC)."""
    if modo != "hs256":
        pytest.skip("solo HS256")
    privada, _ = tokens._claves_rsa(clave_rsa)
    with pytest.raises(tokens.TokenFirmaError):
        tokens.validar(jwt.encode(_claims_rsa(str(uuid.uuid4()), 1), privada, algorithm="RS256"))


def test_confusion_de_algoritmo_es_401(modo, clave_rsa):
    """HS256 firmado con la clave pública como secreto: no tiene que pasar."""
    _, publica = tokens._claves_rsa(clave_rsa)
    claims = _claims_rsa(str(uuid.uuid4()), 1, carpeta_id=str(uuid.uuid4()))

    # Armado a mano: python-jose se niega a firmar HMAC con una clave PEM.
    def b64(datos: bytes) -> str:
        return base64.urlsafe_b64encode(datos).rstrip(b"=").decode()

    cabeza = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    cuerpo = b64(json.dumps(claims).encode())
    firma = hmac.new(publica.encode(), f"{cabeza}.{cuerpo}".encode(), hashlib.sha256).digest()
    with pytest.raises(tokens.TokenFirmaError):
        tokens.validar(f"{cabeza}.{cuerpo}.{b64(firma)}")


def test_listado_paginado_filtrado_y_buscado(client, auth_headers, convertidor):
    uid = _user_id(client, auth_headers)
    sin_firma, firmado, en_carpeta = (_escrito(client, auth_headers) for _ in range(3))
    _escrito(client, auth_headers, estado="borrador")  # los borradores no se listan
    with Session(engine) as s:
        s.add(
            FirmaEscrito(
                escrito_id=firmado,
                user_id=uid,
                archivo="x.pdf",
                sha256="0" * 64,
                tamanio=1,
                certificado_cn="GOMEZ Ana",
            )
        )
        s.commit()
    _crear_carpeta(client, auth_headers, [en_carpeta])

    def ids(**params) -> tuple[list[int], int]:
        r = client.get("/firma/escritos", params=params, headers=auth_headers)
        assert r.status_code == 200, r.text
        return [e["id"] for e in r.json()], int(r.headers["X-Total-Count"])

    assert ids() == ([en_carpeta, firmado, sin_firma], 3)
    assert ids(limit=2, offset=2) == ([sin_firma], 3)
    assert ids(filtro="sin-firma") == ([en_carpeta, sin_firma], 2)
    assert ids(filtro="firmados") == ([firmado], 1)
    assert ids(filtro="en-carpeta") == ([en_carpeta], 1)
    assert ids(q="gomez") == ([firmado], 1)  # busca también por firmante
    assert (
        client.get("/firma/escritos", params={"filtro": "otro"}, headers=auth_headers).status_code
        == 422
    )


def test_carpetas_paginadas(client, auth_headers, convertidor):
    creadas = [
        _crear_carpeta(client, auth_headers, [_escrito(client, auth_headers)])["carpeta"]["id"]
        for _ in range(3)
    ]
    vistas = []
    for offset in (0, 2):
        r = client.get(
            "/firma/carpetas", params={"limit": 2, "offset": offset}, headers=auth_headers
        )
        assert r.headers["X-Total-Count"] == "3"
        vistas += [c["id"] for c in r.json()]
    assert sorted(vistas) == sorted(creadas)
