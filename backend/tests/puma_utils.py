"""Helpers compartidos por los tests que tocan PUMA."""

import uuid
from collections.abc import Callable

import httpx
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.db import engine
from app.models import User

Handler = Callable[[httpx.Request], httpx.Response]


def asociar_persona(client: TestClient, headers: dict[str, str]) -> str:
    """Asigna un id_persona_puma nuevo al usuario de `headers` y lo devuelve."""
    user_id = client.get("/auth/me", headers=headers).json()["id"]
    persona = uuid.uuid4()
    with Session(engine) as s:
        user = s.get(User, user_id)
        assert user is not None
        user.id_persona_puma = persona
        s.add(user)
        s.commit()
    return str(persona)
