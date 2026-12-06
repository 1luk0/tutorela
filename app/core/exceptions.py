"""Excepciones de dominio con código estable y mensaje en español, y sus handlers HTTP."""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import ValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


class DomainError(Exception):
    status_code = 400
    default_code = "DOMAIN_ERROR"

    def __init__(self, message: str, code: str | None = None,
                 fields: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.fields = fields or {}

    def to_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.fields:
            body["fields"] = self.fields
        return {"error": body}


class BusinessRuleViolation(DomainError):
    status_code = 400
    default_code = "BUSINESS_RULE_VIOLATION"


class InvalidStateTransition(DomainError):
    status_code = 409
    default_code = "INVALID_STATE_TRANSITION"


class Conflict(DomainError):
    status_code = 409
    default_code = "CONFLICT"


class StaleVersion(DomainError):
    status_code = 409
    default_code = "STALE_VERSION"

    def __init__(self, message: str = "Otro usuario modificó este registro. Recarga la página e "
                                      "inténtalo de nuevo.") -> None:
        super().__init__(message)


class PermissionDenied(DomainError):
    status_code = 403
    default_code = "PERMISSION_DENIED"

    def __init__(self, message: str = "No tienes permiso para realizar esta acción.") -> None:
        super().__init__(message)


class NotAuthenticated(DomainError):
    status_code = 401
    default_code = "NOT_AUTHENTICATED"

    def __init__(self, message: str = "Debes iniciar sesión.") -> None:
        super().__init__(message)


class NotFound(DomainError):
    status_code = 404
    default_code = "NOT_FOUND"

    def __init__(self, message: str = "El recurso solicitado no existe.") -> None:
        super().__init__(message)


class FileRejected(DomainError):
    default_code = "FILE_REJECTED"

    def __init__(self, message: str, status_code: int = 415, code: str | None = None) -> None:
        super().__init__(message, code=code)
        self.status_code = status_code


class TooManyAttempts(DomainError):
    status_code = 429
    default_code = "TOO_MANY_ATTEMPTS"


_FIELD_MESSAGES = {
    "missing": "Este campo es obligatorio.",
    "string_too_short": "El texto es demasiado corto.",
    "string_too_long": "El texto es demasiado largo.",
    "greater_than_equal": "El valor es menor que el mínimo permitido.",
    "less_than_equal": "El valor es mayor que el máximo permitido.",
    "greater_than": "El valor debe ser mayor.",
    "value_error": "Valor inválido.",
    "date_from_datetime_parsing": "Fecha inválida.",
    "date_parsing": "Fecha inválida (usa AAAA-MM-DD).",
    "decimal_parsing": "Número inválido.",
    "int_parsing": "Número entero inválido.",
    "enum": "Opción no válida.",
    "string_pattern_mismatch": "Formato inválido.",
}


def translate_errors(errors: list[Any]) -> dict[str, str]:
    """Convierte errores de Pydantic en mensajes en español por campo."""
    fields: dict[str, str] = {}
    for err in errors:
        loc = [str(p) for p in err.get("loc", []) if p not in ("body", "query", "path", "form")]
        key = ".".join(loc) or "general"
        msg = err.get("msg", "")
        if msg.startswith("Value error, "):
            msg = msg.removeprefix("Value error, ")
        else:
            msg = _FIELD_MESSAGES.get(err.get("type", ""), "Valor inválido.")
        fields.setdefault(key, msg)
    return fields


def _is_api(request: Request) -> bool:
    return request.url.path.startswith("/api/")


def _error_page(request: Request, status: int, message: str) -> Response:
    templates = getattr(request.app.state, "templates", None)
    if templates is None or request.headers.get("HX-Request"):
        return HTMLResponse(f'<div class="alert-error" role="alert">{_escape(message)}</div>',
                            status_code=status)
    response: Response = templates.TemplateResponse(
        request, "error.html", {"status": status, "message": message}, status_code=status)
    return response


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error_handler(request: Request, exc: DomainError) -> Response:
        if _is_api(request):
            return JSONResponse(exc.to_dict(), status_code=exc.status_code)
        if isinstance(exc, NotAuthenticated):
            from fastapi.responses import RedirectResponse
            return RedirectResponse("/login", status_code=303)
        return _error_page(request, exc.status_code, exc.message)

    @app.exception_handler(RequestValidationError)
    @app.exception_handler(ValidationError)
    async def validation_handler(request: Request,
                                 exc: RequestValidationError | ValidationError) -> Response:
        fields = translate_errors(list(exc.errors()))
        body = {"error": {"code": "VALIDATION_ERROR",
                          "message": "Revisa los datos ingresados.", "fields": fields}}
        if _is_api(request):
            return JSONResponse(body, status_code=422)
        detail = "; ".join(f"{k}: {v}" for k, v in fields.items())
        return _error_page(request, 422, f"Revisa los datos ingresados. {detail}")

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException) -> Response:
        messages = {404: "La página solicitada no existe.", 405: "Método no permitido.",
                    401: "Debes iniciar sesión.", 403: "No tienes permiso."}
        message = messages.get(exc.status_code, str(exc.detail))
        if _is_api(request):
            return JSONResponse({"error": {"code": f"HTTP_{exc.status_code}",
                                           "message": message}}, status_code=exc.status_code)
        return _error_page(request, exc.status_code, message)
