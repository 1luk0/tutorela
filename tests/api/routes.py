"""Enumera rutas efectivas (FastAPI ≥0.165 anida routers como _IncludedRouter)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from fastapi.routing import APIRoute


def iter_api_routes(app: Any) -> Iterator[Any]:
    """Rutas con path completo, methods y dependant (APIRoute o contexto efectivo)."""

    def walk(routes: list[Any]) -> Iterator[Any]:
        for r in routes:
            if hasattr(r, "effective_candidates"):
                yield from walk(r.effective_candidates())
            elif isinstance(r, APIRoute) or isinstance(
                    getattr(r, "original_route", None), APIRoute):
                yield r

    yield from walk(list(app.routes))
