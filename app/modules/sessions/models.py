"""Entidad Clase (`sessions`) con su máquina de estados (data-model.md §3.9, §4.1).

La clase de dominio se llama `TutoringSession` para no confundirse con la sesión de SQLAlchemy.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Boolean, CheckConstraint, Date, Enum, ForeignKey, Index, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    MYSQL_TABLE_ARGS,
    Base,
    DateTime6,
    IdType,
    TimestampMixin,
    UIntType,
    USmallIntType,
)
from app.core.exceptions import BusinessRuleViolation, InvalidStateTransition
from app.modules.sessions.fee_calculator import FeeBreakdown, Modality, validate_duration

Money = Numeric(12, 2)


class SessionStatus(StrEnum):
    PENDIENTE_AUDITORIA = "PENDIENTE_AUDITORIA"
    APROBADA = "APROBADA"
    APLAZADA = "APLAZADA"
    LIQUIDADA = "LIQUIDADA"


class CheckKind(StrEnum):
    PLANNING = "planning"
    FEEDBACK = "feedback"


EDITABLE = frozenset({SessionStatus.PENDIENTE_AUDITORIA, SessionStatus.APLAZADA})

# Tabla de transiciones permitidas (data-model.md §4.1).
TRANSITIONS: dict[str, frozenset[SessionStatus]] = {
    "edit": EDITABLE,
    "delete": EDITABLE,
    "set_check": EDITABLE,
    "approve": EDITABLE,
    "defer": EDITABLE,
    "settle": frozenset({SessionStatus.APROBADA}),
}


def _enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class TutoringSession(TimestampMixin, Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("duration_minutes BETWEEN 15 AND 480 AND MOD(duration_minutes, 15) = 0",
                        name="duration"),
        CheckConstraint("materials_amount >= 0", name="materials_non_negative"),
        CheckConstraint("materials_amount <= applied_materials_cap_per_hour * duration_minutes "
                        "/ 60", name="materials_cap"),
        CheckConstraint("(status IN ('APROBADA','LIQUIDADA')) = (invoice_id IS NOT NULL)",
                        name="status_invoice"),
        Index("ix_sess_cut_tutor_status", "cut_id", "tutor_id", "status"),
        Index("ix_sess_package", "package_id"),
        Index("ix_sess_tutor_date", "tutor_id", "session_date"),
        Index("ix_sess_invoice", "invoice_id"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    tutor_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                          nullable=False)
    package_id: Mapped[int] = mapped_column(IdType, ForeignKey("hour_packages.id",
                                                               ondelete="RESTRICT"),
                                            nullable=False)
    cut_id: Mapped[int] = mapped_column(IdType, ForeignKey("pay_cuts.id", ondelete="RESTRICT"),
                                        nullable=False)
    original_cut_id: Mapped[int] = mapped_column(IdType, ForeignKey("pay_cuts.id",
                                                                    ondelete="RESTRICT"),
                                                 nullable=False)
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(USmallIntType, nullable=False)
    modality: Mapped[Modality] = mapped_column(_enum(Modality, "modality"), nullable=False)
    materials_amount: Mapped[Decimal] = mapped_column(Money, nullable=False, default=Decimal(0))
    applied_hourly_rate: Mapped[Decimal] = mapped_column(Money, nullable=False)
    applied_transport: Mapped[Decimal] = mapped_column(Money, nullable=False)
    applied_materials_cap_per_hour: Mapped[Decimal] = mapped_column(Money, nullable=False)
    fee_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    planning_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    planning_verified_by: Mapped[int | None] = mapped_column(IdType, ForeignKey(
        "users.id", ondelete="RESTRICT"), nullable=True)
    planning_verified_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    feedback_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    feedback_verified_by: Mapped[int | None] = mapped_column(IdType, ForeignKey(
        "users.id", ondelete="RESTRICT"), nullable=True)
    feedback_verified_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    status: Mapped[SessionStatus] = mapped_column(_enum(SessionStatus, "session_status"),
                                                  nullable=False)
    invoice_id: Mapped[int | None] = mapped_column(IdType, ForeignKey(
        "tutor_invoices.id", ondelete="RESTRICT", use_alter=True,
        name="fk_sessions_invoice_id_tutor_invoices"), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    version: Mapped[int] = mapped_column(UIntType, nullable=False)

    __mapper_args__ = {"version_id_col": version}

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("planning_verified", False)
        kwargs.setdefault("feedback_verified", False)
        kwargs.setdefault("version", 1)
        super().__init__(**kwargs)

    # ---------- fábrica ----------
    @classmethod
    def register(cls, *, tutor_id: int, package_id: int, cut_id: int, session_date: date,
                 duration_minutes: int, modality: Modality, fees: FeeBreakdown,
                 today: date) -> TutoringSession:
        cls._validate_date(session_date, today)
        validate_duration(duration_minutes)
        session = cls(tutor_id=tutor_id, package_id=package_id, cut_id=cut_id,
                      original_cut_id=cut_id, session_date=session_date,
                      duration_minutes=duration_minutes, modality=modality,
                      status=SessionStatus.PENDIENTE_AUDITORIA)
        session._apply_fees(fees)
        return session

    # ---------- consultas ----------
    @property
    def has_checks(self) -> bool:
        return bool(self.planning_verified or self.feedback_verified)

    @property
    def is_ready(self) -> bool:
        return bool(self.planning_verified and self.feedback_verified)

    @property
    def is_editable(self) -> bool:
        return self.status in EDITABLE and self.deleted_at is None

    def tutor_can_modify(self, today: date, registration_deadline: date, cut_open: bool) -> bool:
        """FR-021: el tutor edita o elimina sin checks y dentro del plazo de registro."""
        return (self.is_editable and not self.has_checks and cut_open
                and today <= registration_deadline)

    # ---------- comportamiento ----------
    def edit(self, *, session_date: date, duration_minutes: int, modality: Modality,
             fees: FeeBreakdown, today: date) -> None:
        self._guard("edit")
        self._validate_date(session_date, today)
        validate_duration(duration_minutes)
        self.session_date = session_date
        self.duration_minutes = duration_minutes
        self.modality = modality
        self._apply_fees(fees)

    def delete(self, now: datetime) -> None:
        self._guard("delete")
        self.deleted_at = now

    def set_check(self, kind: CheckKind, value: bool, by: int, now: datetime) -> bool:
        """Marca o desmarca un check. Devuelve True si cambió."""
        self._guard("set_check")
        attr = "planning" if kind is CheckKind.PLANNING else "feedback"
        if bool(getattr(self, f"{attr}_verified")) == value:
            return False
        setattr(self, f"{attr}_verified", value)
        setattr(self, f"{attr}_verified_by", by if value else None)
        setattr(self, f"{attr}_verified_at", now if value else None)
        return True

    def approve(self, invoice_id: int) -> None:
        self._guard("approve")
        if not self.is_ready:
            raise BusinessRuleViolation("La clase no tiene ambos checks verificados.",
                                        code="CHECKS_INCOMPLETE")
        self.status = SessionStatus.APROBADA
        self.invoice_id = invoice_id

    def defer(self, next_cut_id: int) -> None:
        self._guard("defer")
        self.status = SessionStatus.APLAZADA
        self.cut_id = next_cut_id

    def settle(self) -> None:
        self._guard("settle")
        self.status = SessionStatus.LIQUIDADA

    # ---------- internos ----------
    def _guard(self, action: str) -> None:
        if self.deleted_at is not None:
            raise InvalidStateTransition("La clase fue eliminada.")
        if self.status not in TRANSITIONS[action]:
            raise InvalidStateTransition(
                f"No se puede realizar esta acción sobre una clase en estado {self.status}.")

    def _apply_fees(self, fees: FeeBreakdown) -> None:
        self.materials_amount = fees.materials_amount
        self.applied_hourly_rate = fees.hourly_rate
        self.applied_transport = fees.transport
        self.applied_materials_cap_per_hour = fees.materials_cap_per_hour
        self.fee_amount = fees.fee_amount
        self.total_amount = fees.total_amount

    @staticmethod
    def _validate_date(session_date: date, today: date) -> None:
        if session_date > today:
            raise BusinessRuleViolation("La fecha de la clase no puede ser futura.",
                                        code="FUTURE_SESSION_DATE",
                                        fields={"session_date": "No puede ser futura."})

    def snapshot(self) -> dict[str, object]:
        return {"session_date": self.session_date, "duration_minutes": self.duration_minutes,
                "modality": self.modality.value, "materials_amount": self.materials_amount,
                "total_amount": self.total_amount}
