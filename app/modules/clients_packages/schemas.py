"""DTOs del módulo clients_packages."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.clients_packages.models import (
    DocumentType,
    PackageStatus,
    PackageType,
    PaymentStatus,
    SettlementMethod,
)

_PHONE_RE = re.compile(r"^\+?\d{7,15}$")


def _phone(v: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", v)
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Teléfono inválido: usa solo números (7 a 15 dígitos).")
    return cleaned


def _name(v: str) -> str:
    v = " ".join(v.split())
    if len(v) < 3:
        raise ValueError("El nombre debe tener al menos 3 caracteres.")
    return v


# ---------------- clientes ----------------
class ClientCreate(BaseModel):
    full_name: str = Field(max_length=150)
    document_number: str | None = Field(default=None, max_length=20)
    phone: str = Field(max_length=20)
    email: EmailStr | None = None
    notes: str | None = Field(default=None, max_length=500)

    _n = field_validator("full_name")(classmethod(lambda cls, v: _name(v)))
    _p = field_validator("phone")(classmethod(lambda cls, v: _phone(v)))

    @field_validator("document_number", "notes", mode="before")
    @classmethod
    def _empty_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v

    @field_validator("email", mode="before")
    @classmethod
    def _empty_email(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


class ClientDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    document_number: str | None
    phone: str
    email: str | None
    notes: str | None
    is_active: bool


# ---------------- acudientes ----------------
class GuardianCreate(BaseModel):
    full_name: str = Field(max_length=150)
    document_type: DocumentType
    document_number: str = Field(min_length=4, max_length=20)
    relationship: str = Field(min_length=3, max_length=50)
    phone: str = Field(max_length=20)
    email: EmailStr

    _n = field_validator("full_name")(classmethod(lambda cls, v: _name(v)))
    _p = field_validator("phone")(classmethod(lambda cls, v: _phone(v)))

    @field_validator("document_number")
    @classmethod
    def _doc(cls, v: str) -> str:
        v = v.replace(".", "").strip()
        if not re.match(r"^[A-Za-z0-9]{4,20}$", v):
            raise ValueError("Número de documento inválido.")
        return v


class GuardianDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    full_name: str
    document_type: DocumentType
    document_number: str
    relationship: str
    phone: str
    email: str


# ---------------- estudiantes ----------------
class StudentCreate(BaseModel):
    full_name: str = Field(max_length=150)
    birth_date: date
    consent_date: date | None = None
    guardian_id: int | None = None

    _n = field_validator("full_name")(classmethod(lambda cls, v: _name(v)))

    @field_validator("consent_date", "guardian_id", mode="before")
    @classmethod
    def _empty_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


class StudentDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    guardian_id: int | None
    full_name: str
    birth_date: date
    is_minor_at_registration: bool
    consent_date: date
    consent_support_path: str | None
    is_active: bool

    @property
    def has_consent_support(self) -> bool:
        return bool(self.consent_support_path)


class ClientDetail(BaseModel):
    client: ClientDTO
    guardians: list[GuardianDTO]
    students: list[StudentDTO]


# ---------------- paquetes ----------------
class PackageCreate(BaseModel):
    client_id: int
    package_type: PackageType
    purchased_minutes: int = Field(gt=0, le=60000)
    student_ids: list[int] = Field(min_length=1)
    tutor_ids: list[int] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _hours(cls, data: object) -> object:
        """Acepta `hours` (contrato REST, p. ej. 10 o 7.5) como alternativa a minutos."""
        if isinstance(data, dict) and "purchased_minutes" not in data and "hours" in data:
            try:
                minutes = Decimal(str(data["hours"]).replace(",", ".")) * 60
            except ArithmeticError:
                raise ValueError("Horas inválidas.") from None
            data = {**data, "purchased_minutes": int(minutes)}
        return data

    @field_validator("purchased_minutes")
    @classmethod
    def _multiple_of_15(cls, v: int) -> int:
        if v % 15:
            raise ValueError("Las horas deben estar en múltiplos de 15 minutos.")
        return v


class PackageDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    client_id: int
    package_type: PackageType
    purchased_minutes: int
    balance_minutes: int
    applied_rate_per_hour: Decimal
    total_value: Decimal
    payment_status: PaymentStatus
    paid_on: date | None
    debt_alert_active: bool
    status: PackageStatus
    student_ids: list[int]
    tutor_ids: list[int]
    version: int | None = None

    @property
    def is_group(self) -> bool:
        return self.package_type is PackageType.GROUP

    @property
    def is_active(self) -> bool:
        return self.status is PackageStatus.ACTIVE

    @property
    def debt_minutes(self) -> int:
        return max(0, -self.balance_minutes)


class PackageQuote(BaseModel):
    package_type: PackageType
    purchased_minutes: int
    rate_per_hour: Decimal
    total_value: Decimal


class SettleDebtRequest(BaseModel):
    method: SettlementMethod
    minutes: int | None = Field(default=None, gt=0)
    target_package_id: int | None = None

    @field_validator("target_package_id", mode="before")
    @classmethod
    def _empty_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


class SettlementDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    package_id: int
    method: SettlementMethod
    minutes: int
    target_package_id: int | None
    unit_price_per_hour: Decimal | None
    amount: Decimal | None
    payment_status: PaymentStatus | None
    paid_on: date | None
    decided_by: int
    decided_at: datetime


class MarkPaidRequest(BaseModel):
    paid_on: date


class TutorAssignment(BaseModel):
    tutor_ids: list[int] = Field(min_length=1)


class PackageRef(BaseModel):
    """Vista mínima de un paquete para otros módulos (sin datos del acudiente)."""

    id: int
    client_id: int
    package_type: PackageType
    is_group: bool
    is_active: bool
    balance_minutes: int
    label: str


class ConsumeResult(BaseModel):
    package_id: int
    balance_minutes: int
    alert_activated: bool
    debt_alert_active: bool


class CashInSummary(BaseModel):
    """Cobros a clientes desde una fecha (por fecha de pago) y lo pendiente por cobrar."""

    collected: Decimal
    receivable: Decimal
    receivable_count: int
    active_packages: int
    debt_packages: int
    debt_minutes: int


class PrepaidBalance(BaseModel):
    """Horas ya vendidas que aún no se han dictado (saldo positivo de paquetes activos)."""

    minutes: int
    value: Decimal
    packages_count: int


class IncomeSummary(BaseModel):
    packages_paid: Decimal
    packages_pending: Decimal
    extra_paid: Decimal
    extra_pending: Decimal
    packages_count: int

    @property
    def total(self) -> Decimal:
        return self.packages_paid + self.packages_pending + self.extra_paid + self.extra_pending
