"""Comandos de administración.

    python -m app.cli create-owner --email duena@example.com --name "Dueña" --document 1000000000
    python -m app.cli reset-password --email duena@example.com
    python -m app.cli seed-demo
    python -m app.cli run-daily-jobs
"""

import argparse
import getpass
import sys

from app.core.container import Container
from app.core.exceptions import DomainError
from app.core.security.passwords import generate_temporary_password


def _ask_password(allow_generate: bool) -> str:
    """Pide la contraseña dos veces sin mostrarla. Vacía = generar (si se permite)."""
    hint = " (vacío = generar)" if allow_generate else ""
    while True:
        first = getpass.getpass(f"Contraseña, mínimo 10 caracteres{hint}: ")
        if not first and allow_generate:
            return ""
        if len(first) < 10:
            print("Debe tener al menos 10 caracteres. Intenta de nuevo.")
            continue
        if getpass.getpass("Repite la contraseña: ") == first:
            return first
        print("Las contraseñas no coinciden. Intenta de nuevo.")


def _reset_password(args: argparse.Namespace) -> int:
    from app.main import build_services

    password = args.password or (_ask_password(allow_generate=False) if sys.stdin.isatty()
                                 else "")
    if not password:
        print("Error: indica la contraseña (--password) o ejecuta en una terminal.",
              file=sys.stderr)
        return 1
    services = build_services()
    session = services.db.new_session()
    try:
        user = Container(services, session).users.reset_owner_password(args.email, password)
        session.commit()
    except DomainError as exc:
        session.rollback()
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1
    finally:
        session.close()
    print(f"Contraseña actualizada para {user.full_name} <{user.email}>. Ya puedes iniciar sesión.")
    return 0


def _create_owner(args: argparse.Namespace) -> int:
    from app.main import build_services

    services = build_services()
    password = args.password or (_ask_password(allow_generate=True) if sys.stdin.isatty()
                                 else "")
    generated = False
    if not password:
        password = generate_temporary_password(14)
        generated = True
    session = services.db.new_session()
    try:
        c = Container(services, session)
        user = c.users.create_owner(full_name=args.name, document_number=args.document,
                                    email=args.email, phone=args.phone, password=password)
        session.commit()
    except DomainError as exc:
        session.rollback()
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1
    finally:
        session.close()
    print(f"Cuenta de Dueña creada: {user.full_name} <{user.email}>")
    if generated:
        print(f"Contraseña generada (guárdala, no se volverá a mostrar): {password}")
    return 0


def _seed_demo(_: argparse.Namespace) -> int:
    from app.demo_seed import DEMO_PASSWORD, seed_demo
    from app.main import build_services

    services = build_services()
    session = services.db.new_session()
    try:
        summary = seed_demo(Container(services, session))
        session.commit()
    except DomainError as exc:
        session.rollback()
        print(f"Error: {exc.message}", file=sys.stderr)
        return 1
    finally:
        session.close()
    print("Datos de demostración creados:")
    for line in summary.lines:
        print(f"  - {line}")
    print()
    print(f"Cuentas (contraseña para todas: {DEMO_PASSWORD}):")
    for role, email in summary.accounts:
        print(f"  {role:<18} {email}")
    return 0


def _run_daily_jobs(_: argparse.Namespace) -> int:
    from app.jobs.scheduler import run_daily_jobs
    from app.main import build_services

    summary = run_daily_jobs(build_services())
    for line in summary:
        print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    owner = sub.add_parser("create-owner", help="Crea la cuenta inicial de la Dueña")
    owner.add_argument("--email", required=True)
    owner.add_argument("--name", required=True)
    owner.add_argument("--document", required=True)
    owner.add_argument("--phone", default="3000000000")
    owner.add_argument("--password", default=None)
    owner.set_defaults(func=_create_owner)

    reset = sub.add_parser("reset-password",
                           help="Restablece la contraseña de la Dueña (recuperación de acceso)")
    reset.add_argument("--email", required=True)
    reset.add_argument("--password", default=None)
    reset.set_defaults(func=_reset_password)

    demo = sub.add_parser("seed-demo", help="Llena la base con datos de demostración")
    demo.set_defaults(func=_seed_demo)

    jobs = sub.add_parser("run-daily-jobs", help="Ejecuta recordatorios y cierre de cortes")
    jobs.set_defaults(func=_run_daily_jobs)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
