"""Protección CSRF por doble envío: cookie `tutorela_csrf` + cabecera o campo `csrf_token`."""

import secrets
from urllib.parse import parse_qs

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CSRF_COOKIE = "tutorela_csrf"
CSRF_HEADER = "x-csrf-token"
CSRF_FIELD = "csrf_token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS", "TRACE"}
EXEMPT_PATHS = {"/api/v1/auth/login", "/login"}


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _cookie(headers: Headers, name: str) -> str | None:
    raw = headers.get("cookie", "")
    for part in raw.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return None


class CsrfMiddleware:
    """Middleware ASGI puro (permite releer el cuerpo de formularios urlencoded)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in SAFE_METHODS \
                or scope["path"] in EXEMPT_PATHS:
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        cookie_token = _cookie(headers, CSRF_COOKIE)
        sent = headers.get(CSRF_HEADER)
        body_messages: list[Message] = []

        if not sent and headers.get("content-type", "").startswith(
                "application/x-www-form-urlencoded"):
            body = b""
            more = True
            while more:
                message = await receive()
                body_messages.append(message)
                body += message.get("body", b"")
                more = message.get("more_body", False)
            values = parse_qs(body.decode("utf-8", errors="ignore")).get(CSRF_FIELD)
            sent = values[0] if values else None

        if not cookie_token or not sent or not secrets.compare_digest(cookie_token, sent):
            await self._reject(scope, send)
            return

        if body_messages:
            queue = list(body_messages)

            async def replay() -> Message:
                if queue:
                    return queue.pop(0)
                return await receive()

            await self.app(scope, replay, send)
        else:
            await self.app(scope, receive, send)

    async def _reject(self, scope: Scope, send: Send) -> None:
        is_api = scope["path"].startswith("/api/")
        if is_api:
            body = ('{"error":{"code":"CSRF_FAILED","message":"La sesión de seguridad del '
                    'formulario expiró. Recarga la página."}}').encode()
            ctype = b"application/json"
        else:
            body = ("La sesión de seguridad del formulario expiró. Recarga la página e "
                    "inténtalo de nuevo.").encode()
            ctype = b"text/plain; charset=utf-8"
        await send({"type": "http.response.start", "status": 403,
                    "headers": [(b"content-type", ctype)]})
        await send({"type": "http.response.body", "body": body})
