"""Utilidades para vistas HTML: render, redirecciones y mensajes flash."""

import json
from typing import Any
from urllib.parse import quote, unquote

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError

from app.core.exceptions import translate_errors

FLASH_COOKIE = "tutorela_flash"


def render(request: Request, template: str, context: dict[str, Any] | None = None,
           status_code: int = 200) -> HTMLResponse:
    templates = request.app.state.templates
    response: HTMLResponse = templates.TemplateResponse(request, template, context or {},
                                                        status_code=status_code)
    return response


def redirect(url: str, message: str | None = None, kind: str = "success") -> Response:
    response = RedirectResponse(url, status_code=303)
    if message:
        response.set_cookie(FLASH_COOKIE, quote(json.dumps({"m": message, "k": kind})),
                            max_age=60, httponly=True, samesite="lax", path="/")
    return response


def hx_redirect(url: str, message: str | None = None, kind: str = "success") -> Response:
    """Redirección para peticiones HTMX (cabecera HX-Redirect)."""
    response = Response(status_code=204, headers={"HX-Redirect": url})
    if message:
        response.set_cookie(FLASH_COOKIE, quote(json.dumps({"m": message, "k": kind})),
                            max_age=60, httponly=True, samesite="lax", path="/")
    return response


def read_flash(request: Request) -> dict[str, str] | None:
    raw = request.cookies.get(FLASH_COOKIE)
    if not raw:
        return None
    try:
        data = json.loads(unquote(raw))
        return {"message": str(data["m"]), "kind": str(data.get("k", "success"))}
    except (ValueError, KeyError, TypeError):
        return None


def form_errors(exc: Exception) -> dict[str, Any]:
    """Convierte un DomainError o un ValidationError de Pydantic en contexto de plantilla."""
    if isinstance(exc, ValidationError):
        fields = translate_errors(list(exc.errors()))
        return {"error": "Revisa los datos marcados.", "field_errors": fields}
    return {"error": getattr(exc, "message", str(exc)),
            "field_errors": getattr(exc, "fields", {}) or {}}
