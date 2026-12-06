"""Páginas /usuarios: lista con filtros, alta, edición, activar/desactivar y reinicio de clave."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response
from pydantic import ValidationError

from app.core.container import Container, get_container
from app.core.exceptions import DomainError
from app.core.security.rbac import Permission, Principal, Role, require
from app.core.web import form_errors, redirect, render
from app.modules.users.schemas import UserCreate, UserUpdate

router = APIRouter(include_in_schema=False)
MANAGE = require(Permission.MANAGE_USERS)


def _role(value: str | None) -> Role | None:
    try:
        return Role(value) if value else None
    except ValueError:
        return None


@router.get("/usuarios")
def users_page(request: Request, role: str | None = None, active: str | None = None,
               q: str | None = None, p: Principal = Depends(MANAGE),
               c: Container = Depends(get_container)) -> Response:
    active_filter = {"1": True, "0": False}.get(active or "")
    users = c.users.list(p, _role(role), active_filter, q)
    return render(request, "users/list.html",
                  {"users": [u for u in users if u.role != Role.OWNER],
                   "filters": {"role": role or "", "active": active or "", "q": q or ""},
                   "roles": [Role.TUTOR, Role.ACCOUNTANT]})


@router.get("/usuarios/nuevo")
def new_user_page(request: Request, p: Principal = Depends(MANAGE)) -> Response:
    return render(request, "users/form.html", {"form": {"role": "TUTOR"}, "user": None})


@router.post("/usuarios/nuevo")
def create_user(request: Request, role: str = Form(""), full_name: str = Form(""),
                document_number: str = Form(""), email: str = Form(""), phone: str = Form(""),
                p: Principal = Depends(MANAGE), c: Container = Depends(get_container)) -> Response:
    form = {"role": role, "full_name": full_name, "document_number": document_number,
            "email": email, "phone": phone}
    try:
        created = c.users.create(p, UserCreate(**form))
    except (DomainError, ValidationError) as exc:
        return render(request, "users/form.html", {"form": form, "user": None,
                                                   **form_errors(exc)}, status_code=400)
    return render(request, "users/created.html",
                  {"user": created.user, "password": created.temporary_password})


@router.get("/usuarios/{user_id}")
def edit_user_page(request: Request, user_id: int, p: Principal = Depends(MANAGE),
                   c: Container = Depends(get_container)) -> Response:
    user = c.users.get_visible(p, user_id)
    return render(request, "users/form.html", {"user": user, "form": user.model_dump()})


@router.post("/usuarios/{user_id}")
def update_user(request: Request, user_id: int, full_name: str = Form(""),
                email: str = Form(""), phone: str = Form(""), p: Principal = Depends(MANAGE),
                c: Container = Depends(get_container)) -> Response:
    form = {"full_name": full_name, "email": email, "phone": phone}
    try:
        c.users.update_contact(p, user_id, UserUpdate(**form))
    except (DomainError, ValidationError) as exc:
        user = c.users.get_visible(p, user_id)
        return render(request, "users/form.html",
                      {"user": user, "form": {**user.model_dump(), **form},
                       **form_errors(exc)}, status_code=400)
    return redirect("/usuarios", "Datos actualizados.")


@router.post("/usuarios/{user_id}/estado")
def toggle_user(user_id: int, active: str = Form(""), p: Principal = Depends(MANAGE),
                c: Container = Depends(get_container)) -> Response:
    if active == "1":
        user = c.users.activate(p, user_id)
        return redirect("/usuarios", f"{user.full_name} fue activado.")
    user = c.users.deactivate(p, user_id)
    return redirect("/usuarios", f"{user.full_name} fue desactivado; sus sesiones se cerraron.")


@router.post("/usuarios/{user_id}/clave")
def reset_password(request: Request, user_id: int, p: Principal = Depends(MANAGE),
                   c: Container = Depends(get_container)) -> Response:
    password = c.users.reset_password(p, user_id)
    return render(request, "users/created.html",
                  {"user": c.users.get_visible(p, user_id), "password": password,
                   "reset": True})
