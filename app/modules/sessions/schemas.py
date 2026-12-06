"""DTOs del módulo sessions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.sessions.fee_calculator import Modality
from app.modules.sessions.models import SessionStatus

__all__ = ["CutRef", "Modality", "SessionDTO", "SessionStatus"]
from app.shared.money import parse_money


@dataclass(frozen=True)
class CutRef:
    """Vista mínima de un corte quincenal, entregada por el puerto CutQueryPort."""

    id: int
    period_start: date
    cut_date: date
    registration_deadline: date
    approval_deadline: datetime
    is_open: bool


def _money(v: object) -> object:
    if v is None or (isinstance(v, str) and not v.strip()):
        return Decimal(0)
    if isinstance(v, str):
        return parse_money(v)
    return v


class SessionCreate(BaseModel):
    package_id: int
    session_date: date
    duration_minutes: int = Field(ge=15, le=480)
    modality: Modality
    materials_amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=12, decimal_places=2)

    _m = field_validator("materials_amount", mode="before")(classmethod(
        lambda cls, v: _money(v)))

    @field_validator("duration_minutes")
    @classmethod
    def _q(cls, v: int) -> int:
        if v % 15:
            raise ValueError("La duración debe estar en fracciones de 15 minutos.")
        return v


class SessionUpdate(BaseModel):
    session_date: date
    duration_minutes: int = Field(ge=15, le=480)
    modality: Modality
    materials_amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=12, decimal_places=2)
    version: int
    reason: str | None = Field(default=None, max_length=500)

    _m = field_validator("materials_amount", mode="before")(classmethod(
        lambda cls, v: _money(v)))

    @field_validator("reason", mode="before")
    @classmethod
    def _strip(cls, v: object) -> object:
        return v.strip() or None if isinstance(v, str) else v


class SessionDelete(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class ChecksUpdate(BaseModel):
    planning_verified: bool
    feedback_verified: bool
    version: int | None = None


class SessionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    tutor_id: int
    package_id: int
    cut_id: int
    original_cut_id: int
    session_date: date
    duration_minutes: int
    modality: Modality
    materials_amount: Decimal
    applied_hourly_rate: Decimal
    applied_transport: Decimal
    applied_materials_cap_per_hour: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    planning_verified: bool
    planning_verified_by: int | None
    planning_verified_at: datetime | None
    feedback_verified: bool
    feedback_verified_by: int | None
    feedback_verified_at: datetime | None
    status: str
    invoice_id: int | None
    version: int

    @property
    def is_ready(self) -> bool:
        return self.planning_verified and self.feedback_verified

    @property
    def was_deferred(self) -> bool:
        return self.cut_id != self.original_cut_id


class SessionView(BaseModel):
    """Clase con datos de presentación y permisos calculados para el usuario actual."""

    session: SessionDTO
    package_label: str
    can_modify: bool


class RegistrationResult(BaseModel):
    session: SessionDTO
    cut_id: int
    cut_date: date
    deferred_to_next: bool
    package_balance_minutes: int
    debt_alert: bool


class FeeQuote(BaseModel):
    hourly_rate: Decimal
    transport: Decimal
    max_materials: Decimal
    materials_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal
    error: str | None = None


class ApprovalOutcome(BaseModel):
    approved: list[SessionDTO]
    deferred: int


class UnbilledSummary(BaseModel):
    """Clases registradas que aún no entran en una cuenta de cobro (por auditar o aplazadas)."""

    count: int
    amount: Decimal
    pending_audit: int
    deferred: int


class HoursSummary(BaseModel):
    total_minutes: int
    approved_minutes: int
    pending_minutes: int
    sessions_count: int
    by_tutor: dict[int, int] = Field(default_factory=dict)
