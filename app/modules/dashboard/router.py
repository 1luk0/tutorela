"""API del dashboard financiero (/api/v1/dashboard)."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.core.container import Container, get_container
from app.core.security.rbac import Permission, Principal, require
from app.modules.dashboard.schemas import AnnualSummary, CompanyState, DashboardSummary

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def summary(from_: date | None = Query(default=None, alias="from"),
            to: date | None = None, cut_id: int | None = None, month: str | None = None,
            p: Principal = Depends(require(Permission.VIEW_DASHBOARD)),
            c: Container = Depends(get_container)) -> DashboardSummary:
    period = c.dashboard.resolve_period(today=c.clock.today(), month=month, cut_id=cut_id,
                                        start=from_, end=to)
    return c.dashboard.summary(p, period)  # type: ignore[no-any-return]


@router.get("/annual", response_model=AnnualSummary)
def annual(year: int | None = None,
           p: Principal = Depends(require(Permission.VIEW_DASHBOARD)),
           c: Container = Depends(get_container)) -> AnnualSummary:
    today = c.clock.today()
    return c.dashboard.annual(p, year or today.year, today)  # type: ignore[no-any-return]


@router.get("/state", response_model=CompanyState)
def state(p: Principal = Depends(require(Permission.VIEW_DASHBOARD)),
          c: Container = Depends(get_container)) -> CompanyState:
    c.cuts.ensure_cuts()
    return c.dashboard.current_state(p, c.clock.today())  # type: ignore[no-any-return]
