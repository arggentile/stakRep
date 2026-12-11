"""Tests de los adjuntos de expedientes y movimientos (requieren DB levantada)."""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.config import settings
from app.db import engine
from app.models import Attachment, EstadoMovimiento, MovimientoExpediente

PDF = ("dictamen.pdf", b"%PDF-1.4 contenido", "application/pdf")
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(autouse=True)
def uploads(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Los archivos van a una carpeta temporal, no a la de desarrollo."""
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def expediente_id(client: TestClient, auth_headers: dict[str, str]) -> int:
    r = client.post(
        "/expedientes", json={"id_expediente_puma": str(uuid.uuid4())}, headers=auth_headers
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.fixture
def estado_id() -> Iterator[str]:
    """Estado de prueba; se borra al terminar para que no aparezca en el selector de la UI."""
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
def movimiento_id(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, estado_id: str
) -> str:
    payload = {
        "id_expediente": expediente_id,
        "id_estado": estado_id,
        "descripcion": "Movimiento con adjuntos",
        "fecha_creacion": "2026-11-20T10:30:00-03:00",
    }
    r = client.post("/movimientos-expediente", json=payload, headers=auth_headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _subir(client: TestClient, headers: dict[str, str], url: str, archivo: tuple = PDF) -> dict:
    r = client.post(url, files={"file": archivo}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def _archivos(carpeta: Path) -> list[Path]:
    return list(carpeta.iterdir())


# ---------- expedientes ----------


def test_subir_adjunto_expediente_ok(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, uploads: Path
) -> None:
    url = f"/expedientes/{expediente_id}/adjuntos"
    a = _subir(client, auth_headers, url)
    assert a["filename"] == "dictamen.pdf"
    assert a["content_type"] == "application/pdf"
    assert a["size"] == len(PDF[1])
    [guardado] = _archivos(uploads)
    assert guardado.suffix == ".pdf" and guardado.name != "dictamen.pdf"

    r = client.get(url, headers=auth_headers)
    assert r.status_code == 200
    assert [x["id"] for x in r.json()] == [a["id"]]

    r = client.get(f"/attachments/{a['id']}/download", headers=auth_headers)
    assert r.status_code == 200
    assert r.content == PDF[1]
    assert "dictamen.pdf" in r.headers["content-disposition"]


def test_subir_adjunto_docx(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int
) -> None:
    archivo = ("escrito.docx", b"PK\x03\x04docx", DOCX_MIME)
    a = _subir(client, auth_headers, f"/expedientes/{expediente_id}/adjuntos", archivo)
    assert a["content_type"] == DOCX_MIME


def test_listar_adjuntos_solo_del_expediente(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int
) -> None:
    otro = client.post(
        "/expedientes", json={"id_expediente_puma": str(uuid.uuid4())}, headers=auth_headers
    ).json()["id"]
    a = _subir(client, auth_headers, f"/expedientes/{expediente_id}/adjuntos")
    _subir(client, auth_headers, f"/expedientes/{otro}/adjuntos")
    r = client.get(f"/expedientes/{expediente_id}/adjuntos", headers=auth_headers)
    assert [x["id"] for x in r.json()] == [a["id"]]


def test_adjuntos_sin_auth(client: TestClient, expediente_id: int) -> None:
    url = f"/expedientes/{expediente_id}/adjuntos"
    assert client.get(url).status_code == 401
    assert client.post(url, files={"file": PDF}).status_code == 401


def test_descargar_sin_auth(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int
) -> None:
    a = _subir(client, auth_headers, f"/expedientes/{expediente_id}/adjuntos")
    assert client.get(f"/attachments/{a['id']}/download").status_code == 401


def test_subir_adjunto_expediente_inexistente(
    client: TestClient, auth_headers: dict[str, str], uploads: Path
) -> None:
    r = client.post("/expedientes/999999999/adjuntos", files={"file": PDF}, headers=auth_headers)
    assert r.status_code == 404
    assert _archivos(uploads) == []


def test_subir_adjunto_tipo_no_permitido(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, uploads: Path
) -> None:
    archivo = ("script.sh", b"#!/bin/sh", "application/x-sh")
    r = client.post(
        f"/expedientes/{expediente_id}/adjuntos", files={"file": archivo}, headers=auth_headers
    )
    assert r.status_code == 400
    assert "no permitido" in r.json()["detail"]
    assert _archivos(uploads) == []


def test_subir_adjunto_vacio(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int
) -> None:
    archivo = ("vacio.pdf", b"", "application/pdf")
    r = client.post(
        f"/expedientes/{expediente_id}/adjuntos", files={"file": archivo}, headers=auth_headers
    )
    assert r.status_code == 400


def test_subir_adjunto_demasiado_grande(
    client: TestClient,
    auth_headers: dict[str, str],
    expediente_id: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "MAX_UPLOAD_MB", 0)
    r = client.post(
        f"/expedientes/{expediente_id}/adjuntos", files={"file": PDF}, headers=auth_headers
    )
    assert r.status_code == 413


def test_borrar_adjunto_expediente_ok(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, uploads: Path
) -> None:
    url = f"/expedientes/{expediente_id}/adjuntos"
    a = _subir(client, auth_headers, url)
    assert client.delete(f"{url}/{a['id']}", headers=auth_headers).status_code == 204
    assert client.get(url, headers=auth_headers).json() == []
    assert _archivos(uploads) == []
    with Session(engine) as s:
        assert s.get(Attachment, a["id"]) is None


def test_borrar_adjunto_de_otro_expediente(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int
) -> None:
    otro = client.post(
        "/expedientes", json={"id_expediente_puma": str(uuid.uuid4())}, headers=auth_headers
    ).json()["id"]
    a = _subir(client, auth_headers, f"/expedientes/{otro}/adjuntos")
    r = client.delete(f"/expedientes/{expediente_id}/adjuntos/{a['id']}", headers=auth_headers)
    assert r.status_code == 404


def test_borrar_expediente_borra_sus_adjuntos(
    client: TestClient,
    auth_headers: dict[str, str],
    expediente_id: int,
    movimiento_id: str,
    uploads: Path,
) -> None:
    a1 = _subir(client, auth_headers, f"/expedientes/{expediente_id}/adjuntos")
    a2 = _subir(client, auth_headers, f"/movimientos-expediente/{movimiento_id}/adjuntos")
    assert len(_archivos(uploads)) == 2
    assert client.delete(f"/expedientes/{expediente_id}", headers=auth_headers).status_code == 204
    assert _archivos(uploads) == []
    with Session(engine) as s:
        assert s.get(Attachment, a1["id"]) is None
        assert s.get(Attachment, a2["id"]) is None


# ---------- movimientos ----------


def test_subir_adjunto_movimiento_ok(
    client: TestClient, auth_headers: dict[str, str], movimiento_id: str
) -> None:
    url = f"/movimientos-expediente/{movimiento_id}/adjuntos"
    a = _subir(client, auth_headers, url)
    r = client.get(url, headers=auth_headers)
    assert r.status_code == 200
    assert [x["id"] for x in r.json()] == [a["id"]]


def test_adjunto_movimiento_no_aparece_en_expediente(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, movimiento_id: str
) -> None:
    _subir(client, auth_headers, f"/movimientos-expediente/{movimiento_id}/adjuntos")
    r = client.get(f"/expedientes/{expediente_id}/adjuntos", headers=auth_headers)
    assert r.json() == []


def test_subir_adjunto_movimiento_inexistente(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    r = client.post(
        f"/movimientos-expediente/{uuid.uuid4()}/adjuntos",
        files={"file": PDF},
        headers=auth_headers,
    )
    assert r.status_code == 404


def test_borrar_adjunto_movimiento_ok(
    client: TestClient, auth_headers: dict[str, str], movimiento_id: str, uploads: Path
) -> None:
    url = f"/movimientos-expediente/{movimiento_id}/adjuntos"
    a = _subir(client, auth_headers, url)
    assert client.delete(f"{url}/{a['id']}", headers=auth_headers).status_code == 204
    assert client.get(url, headers=auth_headers).json() == []
    assert _archivos(uploads) == []


def test_borrar_adjunto_de_expediente_por_ruta_de_movimiento(
    client: TestClient, auth_headers: dict[str, str], expediente_id: int, movimiento_id: str
) -> None:
    a = _subir(client, auth_headers, f"/expedientes/{expediente_id}/adjuntos")
    r = client.delete(
        f"/movimientos-expediente/{movimiento_id}/adjuntos/{a['id']}", headers=auth_headers
    )
    assert r.status_code == 404


def test_borrar_movimiento_borra_sus_adjuntos(
    client: TestClient, auth_headers: dict[str, str], movimiento_id: str, uploads: Path
) -> None:
    a = _subir(client, auth_headers, f"/movimientos-expediente/{movimiento_id}/adjuntos")
    r = client.delete(f"/movimientos-expediente/{movimiento_id}", headers=auth_headers)
    assert r.status_code == 204
    assert _archivos(uploads) == []
    with Session(engine) as s:
        assert s.get(Attachment, a["id"]) is None
