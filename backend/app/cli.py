"""Comandos de administración. Uso: python -m app.cli admin <email>"""

import argparse
import sys

from sqlmodel import Session, select

from app.db import engine
from app.models import User


def hacer_admin(email: str) -> int:
    with Session(engine) as session:
        user = session.exec(select(User).where(User.email == email)).first()
        if not user:
            print(f"No existe un usuario con email {email}", file=sys.stderr)
            return 1
        if user.is_admin:
            print(f"{email} ya era administrador")
            return 0
        user.is_admin = True
        session.add(user)
        session.commit()
        print(f"{email} ahora es administrador")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="comando", required=True)
    p_admin = sub.add_parser("admin", help="Marca un usuario como administrador")
    p_admin.add_argument("email")
    args = parser.parse_args()
    if args.comando == "admin":
        return hacer_admin(args.email)
    return 2


if __name__ == "__main__":
    sys.exit(main())
