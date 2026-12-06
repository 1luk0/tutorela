"""API de autenticación (/api/v1/auth)."""

from fastapi import APIRouter, Depends, Request, Response

from app.core.container import Container, get_container
from app.core.security.rbac import Principal, get_principal
from app.modules.auth.cookies import clear_access_cookie, set_access_cookie
from app.modules.auth.schemas import ChangePasswordRequest, LoginRequest, MeResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", status_code=204)
def login(data: LoginRequest, request: Request,
          c: Container = Depends(get_container)) -> Response:
    result = c.auth.login(data.email, data.password,
                          ip=request.client.host if request.client else None)
    response = Response(status_code=204)
    set_access_cookie(request, response, result.token)
    return response


@router.post("/logout", status_code=204)
def logout(principal: Principal = Depends(get_principal)) -> Response:
    response = Response(status_code=204)
    clear_access_cookie(response)
    return response


@router.get("/me", response_model=MeResponse)
def me(principal: Principal = Depends(get_principal)) -> MeResponse:
    return MeResponse(id=principal.id, full_name=principal.full_name, role=principal.role,
                      permissions=principal.permissions,
                      must_change_password=principal.must_change_password)


@router.post("/change-password", status_code=204)
def change_password(data: ChangePasswordRequest, request: Request,
                    principal: Principal = Depends(get_principal),
                    c: Container = Depends(get_container)) -> Response:
    token = c.auth.change_password(principal.id, data.current_password, data.new_password)
    response = Response(status_code=204)
    set_access_cookie(request, response, token)
    return response
