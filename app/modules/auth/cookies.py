"""Cookies de sesión (HttpOnly, SameSite=Lax, Secure fuera de desarrollo)."""

from fastapi import Request, Response

from app.core.request_context import ACCESS_COOKIE


def set_access_cookie(request: Request, response: Response, token: str) -> None:
    services = request.app.state.services
    response.set_cookie(ACCESS_COOKIE, token, httponly=True,
                        secure=not services.settings.is_development, samesite="lax", path="/",
                        max_age=services.settings.access_token_hours * 3600)
    request.state.keep_access_cookie = True


def clear_access_cookie(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
