"""DTOs del dashboard financiero (US7)."""

from __future__ import annotations

from datetime import date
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
