"""Vistas HTML de autenticación: /login, /logout, /cambiar-contrasena y redirección de inicio."""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.exceptions import DomainError
from app.core.security.rbac import Principal, Role, get_optional_principal, get_principal
from app.core.web import form_errors, redirect, render
from app.modules.auth.cookies import clear_access_cookie, set_access_cookie

router = APIRouter(include_in_schema=False)

HOME_BY_ROLE = {Role.OWNER: "/dashboard", Role.ACCOUNTANT: "/auditoria",
                Role.TUTOR: "/tutor/clases/nueva"}


def home_for(principal: Principal) -> str:
    if principal.must_change_password:
        return "/cambiar-contrasena"
    return HOME_BY_ROLE[principal.role]


@router.get("/")
def index(principal: Principal | None = Depends(get_optional_principal)) -> Response:
    if principal is None:
        return redirect("/login")
    return redirect(home_for(principal))


@router.get("/login")
def login_page(request: Request,
               principal: Principal | None = Depends(get_optional_principal)) -> Response:
    if principal is not None:
        return redirect(home_for(principal))
    return render(request, "auth/login.html", {"email": ""})


@router.post("/login")
def login_submit(request: Request, email: str = Form(""), password: str = Form(""),
                 c: Container = Depends(get_container)) -> Response:
    try:
        result = c.auth.login(email, password,
                              ip=request.client.host if request.client else None)
    except DomainError as exc:
        return render(request, "auth/login.html", {"email": email, **form_errors(exc)},
                      status_code=exc.status_code if exc.status_code != 401 else 400)
    response = redirect(home_for(result.principal))
    set_access_cookie(request, response, result.token)
    return response


@router.post("/logout")
def logout_submit() -> Response:
    response = redirect("/login", "Sesión cerrada.")
    clear_access_cookie(response)
    return response


@router.get("/cambiar-contrasena")
def change_password_page(request: Request,
                         principal: Principal = Depends(get_principal)) -> Response:
    return render(request, "auth/change_password.html", {})


@router.post("/cambiar-contrasena")
def change_password_submit(request: Request, current_password: str = Form(""),
                           new_password: str = Form(""), confirm_password: str = Form(""),
                           principal: Principal = Depends(get_principal),
                           c: Container = Depends(get_container)) -> Response:
    if new_password != confirm_password:
        return render(request, "auth/change_password.html",
                      {"error": "La confirmación no coincide con la nueva contraseña."},
                      status_code=400)
    try:
        token = c.auth.change_password(principal.id, current_password, new_password)
    except DomainError as exc:
        return render(request, "auth/change_password.html", form_errors(exc),
                      status_code=exc.status_code)
    response = redirect(HOME_BY_ROLE[principal.role], "Contraseña actualizada.")
    set_access_cookie(request, response, token)
    return response
