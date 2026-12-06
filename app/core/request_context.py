"""Middleware de contexto por request: sesión de BD, contenedor, usuario autenticado y CSRF.

- Abre una sesión SQLAlchemy por request y la confirma si la respuesta es < 400 (si no,
  rollback): una transacción por caso de uso.
- Autentica la cookie `tutorela_access` (JWT) y deja `request.state.principal`.
- Garantiza la cookie CSRF para los formularios.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.security.csrf import CSRF_COOKIE, new_csrf_token
from app.core.web import FLASH_COOKIE

ACCESS_COOKIE = "tutorela_access"
logger = logging.getLogger("tutorela.request")


class RequestContextMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, services: Any, container_factory: Callable[..., Any],
                 secure_cookies: bool) -> None:
        super().__init__(app)
        self.services = services
        self.container_factory = container_factory
        self.secure_cookies = secure_cookies

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path.startswith("/static/"):
            return await call_next(request)

        started = time.perf_counter()
        session = self.services.db.new_session()
        ip = request.client.host if request.client else None
        container = self.container_factory(self.services, session, ip)
        request.state.container = container
        request.state.principal = None
        csrf = request.cookies.get(CSRF_COOKIE)
        request.state.csrf_token = csrf or new_csrf_token()
        try:
            token = request.cookies.get(ACCESS_COOKIE)
            if token:
                request.state.principal = container.auth.authenticate(token)
            response = await call_next(request)
            if response.status_code < 400:
                session.commit()
            else:
                session.rollback()
        except Exception:
            session.rollback()
            logger.exception("Error no controlado", extra=self._log_fields(request, 500, started))
            raise
        finally:
            session.close()

        if not csrf:
            response.set_cookie(CSRF_COOKIE, request.state.csrf_token, httponly=False,
                                secure=self.secure_cookies, samesite="lax", path="/")
        if token and request.state.principal is None and not getattr(
                request.state, "keep_access_cookie", False):
            response.delete_cookie(ACCESS_COOKIE, path="/")
        is_redirect = 300 <= response.status_code < 400 or "HX-Redirect" in response.headers
        if FLASH_COOKIE in request.cookies and not is_redirect:
            response.delete_cookie(FLASH_COOKIE, path="/")
        response.headers.setdefault("Cache-Control", "no-store")
        logger.info("request", extra=self._log_fields(request, response.status_code, started))
        return response

    @staticmethod
    def _log_fields(request: Request, status: int, started: float) -> dict[str, Any]:
        principal = getattr(request.state, "principal", None)
        route = request.scope.get("route")
        return {
            "event": "request", "method": request.method, "status": status,
            # plantilla de ruta (/clientes/{client_id}), sin query string
            "path": getattr(route, "path", None) or request.url.path,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "user_id": getattr(principal, "id", None),
            "role": getattr(getattr(principal, "role", None), "value", None),
        }
