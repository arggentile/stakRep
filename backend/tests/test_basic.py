"""Tests básicos (requieren DB levantada)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root():
    r = client.get("/")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_login_unauthorized():
    r = client.post("/auth/login", json={"email": "x@x.com", "password": "nope1234"})
    assert r.status_code == 401


def test_me_requires_token():
    r = client.get("/auth/me")
    assert r.status_code == 401
