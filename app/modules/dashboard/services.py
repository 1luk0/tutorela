"""Dashboard financiero (US7). Sin repositorios propios: agrega datos de otros servicios."""

from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

from app.core.exceptions import BusinessRuleViolation
from app.core.security.rbac import Permission, Principal, Role
from app.modules.billing_cuts.services import CutCalendarService, InvoiceService
from app.modules.clients_packages.services import ClientService, PackageService
from app.modules.dashboard.schemas import (
    AlertRow,
    AnnualSummary,
    BalanceSheet,
    CompanyState,
    DashboardSummary,
    MonthRow,
    Period,
    TutorHours,
)
from app.modules.sessions.services import SessionService
from app.modules.settings.services import SettingsService
from app.modules.users.services import UserService
from app.shared.dates import format_date
from app.shared.money import to_money

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


class DashboardService:
    def __init__(self, packages: PackageService, invoices: InvoiceService,
                 sessions: SessionService, cut_calendar: CutCalendarService,
                 users: UserService, settings: SettingsService, clients: ClientService) -> None:
        self._packages = packages
        self._settings = settings
        self._clients = clients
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

    # ---------------- resumen anual y balance general ----------------
    YEARS_BACK = 4

    def annual(self, actor: Principal, year: int, today: date) -> AnnualSummary:
        """Cifras mes a mes del año y balance general (resultado + pendientes + prepagado)."""
        actor.require(Permission.VIEW_DASHBOARD)
        if not (today.year - 20 <= year <= today.year + 1):
            raise BusinessRuleViolation("Año fuera de rango.", code="INVALID_PERIOD")
        months = [self._month_row(year, m, today) for m in range(1, 13)]
        totals = self._sum_rows(months)
        prepaid = self._packages.prepaid_balance()
        balance = BalanceSheet(
            income_paid=totals.income_paid, expenses_paid=totals.expenses_paid,
            cash_result=totals.income_paid - totals.expenses_paid,
            receivable=totals.income_pending, payable=totals.expenses_pending,
            projected_result=(totals.income_paid + totals.income_pending
                              - totals.expenses_paid - totals.expenses_pending),
            prepaid_minutes=prepaid.minutes, prepaid_value=prepaid.value,
            prepaid_packages=prepaid.packages_count)
        years = list(range(today.year, today.year - self.YEARS_BACK - 1, -1))
        if year not in years:
            years.append(year)
        return AnnualSummary(year=year, months=months, totals=totals, balance=balance,
                             years=sorted(years, reverse=True))

    def _month_row(self, year: int, month: int, today: date) -> MonthRow:
        start = date(year, month, 1)
        end = date(year, month, calendar.monthrange(year, month)[1])
        label = MONTHS[month - 1][:3].capitalize()
        if start > today:
            zero = to_money(0)
            return MonthRow(month=month, label=label, income_paid=zero, income_pending=zero,
                            expenses_paid=zero, expenses_pending=zero, net=zero, minutes=0,
                            sessions=0, packages_sold=0, is_future=True)
        income = self._packages.income_summary(start, end)
        expenses = self._invoices.expense_summary(start, end)
        hours = self._sessions.hours_summary(start, end)
        paid_in = income.packages_paid + income.extra_paid
        paid_out = expenses.paid
        return MonthRow(month=month, label=label, income_paid=paid_in,
                        income_pending=income.packages_pending + income.extra_pending,
                        expenses_paid=paid_out, expenses_pending=expenses.pending,
                        net=paid_in - paid_out, minutes=hours.total_minutes,
                        sessions=hours.sessions_count, packages_sold=income.packages_count)

    @staticmethod
    def _sum_rows(rows: list[MonthRow]) -> MonthRow:
        def total(attr: str) -> Decimal:
            return to_money(sum((getattr(r, attr) for r in rows), Decimal(0)))

        return MonthRow(month=0, label="Total", income_paid=total("income_paid"),
                        income_pending=total("income_pending"),
                        expenses_paid=total("expenses_paid"),
                        expenses_pending=total("expenses_pending"), net=total("net"),
                        minutes=sum(r.minutes for r in rows),
                        sessions=sum(r.sessions for r in rows),
                        packages_sold=sum(r.packages_sold for r in rows))

    # ---------------- estado actual ----------------
    def current_state(self, actor: Principal, today: date) -> CompanyState:
        """Dinero estimado, pendientes, compromisos y operación a la fecha de hoy.

        Dinero disponible = saldo inicial de caja (parámetro OPENING_CASH, al inicio del día en
        que rige) + cobrado a clientes desde ese día − pagado a tutores desde ese día.
        """
        actor.require(Permission.VIEW_DASHBOARD)
        opening = self._settings.opening_cash()
        opening_cash = to_money(opening[0]) if opening else to_money(0)
        opening_date = opening[1].date() if opening else None
        since = opening_date or date(2000, 1, 1)
        cash_in = self._packages.cash_in(since)
        cash_out = self._invoices.cash_out(since)
        unbilled = self._sessions.unbilled_summary()
        prepaid = self._packages.prepaid_balance()
        cut = self._cuts.current()
        available = opening_cash + cash_in.collected - cash_out.paid
        return CompanyState(
            as_of=today, opening_cash=opening_cash, opening_date=opening_date,
            collected_since=cash_in.collected, paid_since=cash_out.paid,
            cash_available=available,
            receivable=cash_in.receivable, receivable_count=cash_in.receivable_count,
            payable=cash_out.payable, payable_count=cash_out.payable_count,
            unbilled=unbilled.amount, unbilled_count=unbilled.count,
            net_position=available + cash_in.receivable - cash_out.payable - unbilled.amount,
            prepaid_minutes=prepaid.minutes, prepaid_value=prepaid.value,
            debt_packages=cash_in.debt_packages, debt_minutes=cash_in.debt_minutes,
            active_tutors=len(self._users.list(actor, role=Role.TUTOR, active=True)),
            active_clients=len(self._clients.list(actor, active=True)),
            active_packages=cash_in.active_packages,
            pending_audit=unbilled.pending_audit, deferred_sessions=unbilled.deferred,
            pending_review=cash_out.pending_review,
            cut_date=cut.cut_date, registration_deadline=cut.registration_deadline,
            approval_deadline=cut.approval_deadline)
