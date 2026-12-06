"""Dashboard financiero (US7). Sin repositorios propios: agrega datos de otros servicios."""

from __future__ import annotations

import calendar
from datetime import date

from app.core.exceptions import BusinessRuleViolation
from app.core.security.rbac import Permission, Principal
from app.modules.billing_cuts.services import CutCalendarService, InvoiceService
from app.modules.clients_packages.services import PackageService
from app.modules.dashboard.schemas import AlertRow, DashboardSummary, Period, TutorHours
from app.modules.sessions.services import SessionService
from app.modules.users.services import UserService
from app.shared.dates import format_date

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


class DashboardService:
    def __init__(self, packages: PackageService, invoices: InvoiceService,
                 sessions: SessionService, cut_calendar: CutCalendarService,
                 users: UserService) -> None:
        self._packages = packages
        self._invoices = invoices
        self._sessions = sessions
        self._cuts = cut_calendar
        self._users = users

    def resolve_period(self, *, today: date, month: str | None = None,
                       cut_id: int | None = None, start: date | None = None,
                       end: date | None = None) -> Period:
        """Prioridad: rango explícito > corte > mes (AAAA-MM) > mes actual."""
        if start and end:
            if end < start:
                raise BusinessRuleViolation("La fecha final debe ser posterior a la inicial.",
                                            code="INVALID_PERIOD")
            return Period(start=start, end=end,
                          label=f"{format_date(start)} – {format_date(end)}")
        if cut_id:
            cut = self._cuts.get(cut_id)
            return Period(start=cut.period_start, end=cut.period_end,
                          label=f"Quincena con corte {format_date(cut.cut_date)}")
        year, mon = today.year, today.month
        if month:
            try:
                year, mon = (int(x) for x in month.split("-", 1))
                date(year, mon, 1)
            except ValueError:
                raise BusinessRuleViolation("Mes inválido (usa AAAA-MM).",
                                            code="INVALID_PERIOD") from None
        last = calendar.monthrange(year, mon)[1]
        return Period(start=date(year, mon, 1), end=date(year, mon, last),
                      label=f"{MONTHS[mon - 1].capitalize()} {year}")

    def summary(self, actor: Principal, period: Period) -> DashboardSummary:
        actor.require(Permission.VIEW_DASHBOARD)
        income = self._packages.income_summary(period.start, period.end)
        expenses = self._invoices.expense_summary(period.start, period.end)
        hours = self._sessions.hours_summary(period.start, period.end)
        alerts = self._packages.list_alerts(actor)
        labels = self._packages.labels([a.id for a in alerts])
        names = {u.id: u.full_name for u in self._users.list(actor)}
        by_tutor = sorted((TutorHours(tutor_id=tid, tutor_name=names.get(tid, f"Tutor {tid}"),
                                      minutes=m) for tid, m in hours.by_tutor.items()),
                          key=lambda t: -t.minutes)
        return DashboardSummary(
            period=period,
            income_paid=income.packages_paid + income.extra_paid,
            income_pending=income.packages_pending + income.extra_pending,
            income_packages_paid=income.packages_paid,
            income_packages_pending=income.packages_pending,
            income_extra_paid=income.extra_paid, income_extra_pending=income.extra_pending,
            packages_sold=income.packages_count,
            expenses_paid=expenses.paid, expenses_paid_count=expenses.paid_count,
            expenses_pending=expenses.pending, expenses_pending_count=expenses.pending_count,
            alerts=[AlertRow(package_id=a.id, client_id=a.client_id,
                             label=labels.get(a.id, f"#{a.id}"),
                             balance_minutes=a.balance_minutes) for a in alerts],
            total_minutes=hours.total_minutes, approved_minutes=hours.approved_minutes,
            pending_minutes=hours.pending_minutes, sessions_count=hours.sessions_count,
            hours_by_tutor=by_tutor)
