"""Página /dashboard de la Dueña."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.exceptions import DomainError
from app.core.security.rbac import Permission, Principal, require
from app.core.web import render

router = APIRouter(include_in_schema=False)


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


@router.get("/dashboard")
def dashboard(request: Request, month: str | None = None, cut_id: str | None = None,
              desde: str | None = None, hasta: str | None = None,
              p: Principal = Depends(require(Permission.VIEW_DASHBOARD)),
              c: Container = Depends(get_container)) -> Response:
    today = c.clock.today()
    error = None
    cut = int(cut_id) if cut_id and cut_id.isdigit() else None
    try:
        period = c.dashboard.resolve_period(today=today, month=month or None, cut_id=cut,
                                            start=_date(desde), end=_date(hasta))
    except DomainError as exc:
        error = exc.message
        period = c.dashboard.resolve_period(today=today)
    c.cuts.ensure_cuts()
    return render(request, "dashboard/index.html",
                  {"s": c.dashboard.summary(p, period), "error": error,
                   "cuts": c.cuts.list_cuts(p, today.year),
                   "filters": {"month": month or "", "cut_id": cut or "", "desde": desde or "",
                               "hasta": hasta or ""}})
