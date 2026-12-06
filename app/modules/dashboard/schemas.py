"""DTOs del dashboard financiero (US7)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel


class Period(BaseModel):
    start: date
    end: date
    label: str


class AlertRow(BaseModel):
    package_id: int
    client_id: int
    label: str
    balance_minutes: int


class TutorHours(BaseModel):
    tutor_id: int
    tutor_name: str
    minutes: int


class DashboardSummary(BaseModel):
    period: Period
    income_paid: Decimal
    income_pending: Decimal
    income_packages_paid: Decimal
    income_packages_pending: Decimal
    income_extra_paid: Decimal
    income_extra_pending: Decimal
    packages_sold: int
    expenses_paid: Decimal
    expenses_paid_count: int
    expenses_pending: Decimal
    expenses_pending_count: int
    alerts: list[AlertRow]
    total_minutes: int
    approved_minutes: int
    pending_minutes: int
    sessions_count: int
    hours_by_tutor: list[TutorHours]


class BalanceSheet(BaseModel):
    """Balance general del periodo: resultado de caja, pendientes y prepagado sin dictar."""

    income_paid: Decimal
    expenses_paid: Decimal
    cash_result: Decimal
    receivable: Decimal
    payable: Decimal
    projected_result: Decimal
    prepaid_minutes: int
    prepaid_value: Decimal
    prepaid_packages: int


class MonthRow(BaseModel):
    month: int
    label: str
    income_paid: Decimal
    income_pending: Decimal
    expenses_paid: Decimal
    expenses_pending: Decimal
    net: Decimal
    minutes: int
    sessions: int
    packages_sold: int
    is_future: bool = False


class AnnualSummary(BaseModel):
    year: int
    months: list[MonthRow]
    totals: MonthRow
    balance: BalanceSheet
    years: list[int]


class CompanyState(BaseModel):
    """Estado actual de la empresa a una fecha (foto, no periodo)."""

    as_of: date
    # dinero
    opening_cash: Decimal
    opening_date: date | None
    collected_since: Decimal
    paid_since: Decimal
    cash_available: Decimal
    receivable: Decimal
    receivable_count: int
    payable: Decimal
    payable_count: int
    unbilled: Decimal
    unbilled_count: int
    net_position: Decimal
    # compromisos
    prepaid_minutes: int
    prepaid_value: Decimal
    debt_packages: int
    debt_minutes: int
    # operación
    active_tutors: int
    active_clients: int
    active_packages: int
    pending_audit: int
    deferred_sessions: int
    pending_review: int
    cut_date: date
    registration_deadline: date
    approval_deadline: datetime
