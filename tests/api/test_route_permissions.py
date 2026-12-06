"""T124: toda ruta no pública exige sesión (get_principal / require)."""

from typing import Any

import pytest

from tests.api.routes import iter_api_routes

pytestmark = pytest.mark.api

PUBLIC = {"/login", "/api/v1/auth/login", "/health", "/", "/logout", "/api/v1/auth/logout"}


def _calls(dependant: Any) -> list[Any]:
    out = []
    for d in dependant.dependencies:
        out.append(d.call)
        out.extend(_calls(d))
    return out


def _protected(route: Any) -> bool:
    for call in _calls(route.dependant):
        name = getattr(call, "__name__", "")
        if name == "get_principal" or name.startswith("require_") or hasattr(
                call, "required_permission"):
            return True
    return False


def test_every_non_public_route_requires_principal(app: Any) -> None:
    routes = list(iter_api_routes(app))
    assert len(routes) > 60
    unprotected = [f"{sorted(r.methods)} {r.path}" for r in routes
                   if r.path not in PUBLIC and not _protected(r)]
    assert unprotected == []


def test_anonymous_requests_rejected(client: Any, app: Any) -> None:
    for r in iter_api_routes(app):
        if r.path in PUBLIC or "{" in r.path or "GET" not in r.methods:
            continue
        resp = client.get(r.path)
        assert resp.status_code in (401, 302, 303), (r.path, resp.status_code)
