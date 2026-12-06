"""Configuración de Jinja2 (autoescape activo) con filtros de formato colombiano."""

from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.core.security.csrf import CSRF_COOKIE
from app.core.security.rbac import Permission
from app.core.web import read_flash
from app.shared.dates import format_date, format_datetime
from app.shared.money import format_cop, format_hours

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

STATUS_LABELS: dict[str, tuple[str, str]] = {
    # Clase (Glosario de estados de spec.md)
    "PENDIENTE_AUDITORIA": ("Pendiente de auditoría", "amber"),
    "APROBADA": ("Aprobada", "blue"),
    "APLAZADA": ("Aplazada", "orange"),
    "LIQUIDADA": ("Liquidada", "green"),
    # Cuenta de cobro
    "GENERADA": ("Generada", "gray"),
    "FIRMADA_SUBIDA": ("Firmada subida", "blue"),
    "RECHAZADA": ("Rechazada", "red"),
    "APROBADA_PAGO": ("Aprobada para pago", "indigo"),
    "PAGADA": ("Pagada", "green"),
    # Paquetes y pagos
    "PENDING": ("Pendiente de pago", "amber"),
    "PAID": ("Pagado", "green"),
    "ACTIVE": ("Activo", "green"),
    "CLOSED": ("Cerrado", "gray"),
    "OPEN": ("Abierto", "green"),
}


def _status_label(value: Any) -> str:
    key = getattr(value, "value", value)
    return STATUS_LABELS.get(str(key), (str(key), "gray"))[0]


def _status_color(value: Any) -> str:
    key = getattr(value, "value", value)
    return STATUS_LABELS.get(str(key), (str(key), "gray"))[1]


def build_templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR),
                                context_processors=[_context])
    env = templates.env
    env.autoescape = True
    env.filters.update({"cop": format_cop, "hours": format_hours, "date": format_date,
                        "datetime": format_datetime, "status_label": _status_label,
                        "status_color": _status_color})
    env.globals["Permission"] = Permission
    return templates


def _context(request: Request) -> dict[str, Any]:
    return {
        "principal": getattr(request.state, "principal", None),
        "csrf_token": getattr(request.state, "csrf_token", None)
        or request.cookies.get(CSRF_COOKIE, ""),
        "flash": read_flash(request),
        "is_htmx": bool(request.headers.get("HX-Request")),
    }
