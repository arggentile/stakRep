"""Rate limit del API del firmador. Port de syncfirma `models/RateLimitIdentity.php`.

Yii guardaba el "allowance" por IP en la caché. Acá es una ventana fija en la tabla
`firma_limite`, actualizada con un único upsert atómico de Postgres: funciona igual con varios
workers y no depende de la memoria del proceso.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import HTTPException, Request, Response
from sqlalchemy import case, literal
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session

from app.config import settings
from app.db import engine
from app.models import FirmaLimite, utcnow


@dataclass
class Consumo:
    limite: int
    restantes: int
    reinicia_en: int  # segundos hasta que se abre una ventana nueva


def consumir(clave: str, ahora: datetime | None = None) -> Consumo:
    """Suma un pedido a la ventana de `clave` y devuelve cuántos quedan."""
    ahora = ahora or utcnow()
    limite = settings.FIRMA_LIMITE_PEDIDOS
    ventana_seg = settings.FIRMA_LIMITE_VENTANA_SEG
    corte = ahora - timedelta(seconds=ventana_seg)
    tabla = FirmaLimite.__table__  # type: ignore[attr-defined]
    vencida = tabla.c.ventana <= corte

    stmt = (
        insert(tabla)
        .values(clave=clave, ventana=ahora, cantidad=1)
        .on_conflict_do_update(
            index_elements=[tabla.c.clave],
            set_={
                "ventana": case((vencida, literal(ahora)), else_=tabla.c.ventana),
                "cantidad": case((vencida, 1), else_=tabla.c.cantidad + 1),
            },
        )
        .returning(tabla.c.ventana, tabla.c.cantidad)
    )
    with Session(engine) as session:
        ventana, cantidad = session.execute(stmt).one()
        session.commit()

    reinicia_en = max(1, int((ventana + timedelta(seconds=ventana_seg) - ahora).total_seconds()))
    # restantes = -1: se pasó del límite.
    restantes = limite - cantidad if cantidad <= limite else -1
    return Consumo(limite=limite, restantes=restantes, reinicia_en=reinicia_en)


def clave_ip(ip: str) -> str:
    return "ip:" + hashlib.md5(ip.encode()).hexdigest()  # noqa: S324 (no es criptográfico)


def limitar_por_ip(request: Request, response: Response) -> None:
    """Dependencia FastAPI: 429 al pasarse; headers X-Rate-Limit-* como `RateLimiter` de Yii."""
    ip = request.client.host if request.client else "desconocida"
    c = consumir(clave_ip(ip))
    headers = {
        "X-Rate-Limit-Limit": str(c.limite),
        "X-Rate-Limit-Remaining": str(max(0, c.restantes)),
        "X-Rate-Limit-Reset": str(c.reinicia_en),
    }
    if c.restantes < 0:
        raise HTTPException(
            429,
            "Demasiados pedidos al firmador. Esperá un momento y volvé a intentar.",
            headers={**headers, "Retry-After": str(c.reinicia_en)},
        )
    response.headers.update(headers)
