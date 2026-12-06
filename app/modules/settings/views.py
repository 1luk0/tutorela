"""Página /configuracion: parámetros vigentes, cambio e historial."""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.exceptions import DomainError, NotFound
from app.core.security.rbac import Permission, Principal, require
from app.core.web import redirect, render
from app.modules.settings.models import SettingKey

router = APIRouter(include_in_schema=False)


@router.get("/configuracion")
def settings_page(request: Request, p: Principal = Depends(require(Permission.VIEW_SETTINGS)),
                  c: Container = Depends(get_container)) -> Response:
    return render(request, "settings/index.html", {"settings": c.settings.list_current(p)})


@router.get("/configuracion/{key}/historial")
def settings_history(request: Request, key: str,
                     p: Principal = Depends(require(Permission.VIEW_SETTINGS_HISTORY)),
                     c: Container = Depends(get_container)) -> Response:
    try:
        k = SettingKey(key)
    except ValueError:
        raise NotFound("El parámetro no existe.")
    history = c.settings.history(p, k)
    users = {}
    for h in history:
        if h.changed_by not in users:
            u = c.users.find(h.changed_by)
            users[h.changed_by] = u.full_name if u else "—"
    displays = [c.settings.display(k, c.settings.decode(k, h.value)) for h in history]
    return render(request, "settings/_history.html",
                  {"rows": list(zip(history, displays, strict=True)), "users": users})


@router.post("/configuracion/{key}")
def settings_change(request: Request, key: str, value: str = Form(""), reason: str = Form(""),
                    p: Principal = Depends(require(Permission.MANAGE_SETTINGS)),
                    c: Container = Depends(get_container)) -> Response:
    try:
        k = SettingKey(key)
        view = c.settings.change(p, k, value, reason=reason.strip() or None)
    except ValueError:
        raise NotFound("El parámetro no existe.")
    except DomainError as exc:
        return redirect("/configuracion", exc.message, "error")
    return redirect("/configuracion", f"{view.label}: nuevo valor {view.display_value}.")
