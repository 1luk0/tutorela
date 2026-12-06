"""Entidades de cortes y cuentas de cobro (data-model.md §3.10–§3.14, §4.2)."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from sqlalchemy import (
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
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
from app.shared.money import to_money

Money = Numeric(12, 2)


def _enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class CutStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


class PayCut(TimestampMixin, Base):
    __tablename__ = "pay_cuts"
    __table_args__ = (CheckConstraint("period_end >= period_start", name="period_range"),
                      MYSQL_TABLE_ARGS)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    period_start: Mapped[date] = mapped_column(Date, nullable=False, unique=True)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    cut_date: Mapped[date] = mapped_column(Date, nullable=False)
    registration_deadline: Mapped[date] = mapped_column(Date, nullable=False)
    approval_deadline: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    status: Mapped[CutStatus] = mapped_column(
        Enum(CutStatus, name="cut_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False, default=CutStatus.OPEN)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("status", CutStatus.OPEN)
        super().__init__(**kwargs)

    def is_registration_open(self, today: date) -> bool:
        return self.status == CutStatus.OPEN and today <= self.registration_deadline

    def is_approval_open(self, now_utc: datetime) -> bool:
        return self.status == CutStatus.OPEN and now_utc <= self.approval_deadline

    def is_expired(self, now_utc: datetime) -> bool:
        return self.status == CutStatus.OPEN and now_utc > self.approval_deadline

    def close(self, now_utc: datetime) -> None:
        if self.status == CutStatus.OPEN:
            self.status = CutStatus.CLOSED
            self.closed_at = now_utc

    def mark_reminder_sent(self, now_utc: datetime) -> None:
        self.reminder_sent_at = now_utc

    @property
    def label(self) -> str:
        return f"Corte {self.cut_date.strftime('%d/%m/%Y')}"



class CutTutorApproval(Base):
    """Aprobación del corte de un tutor (una sola vez por corte y tutor)."""

    __tablename__ = "cut_tutor_approvals"
    __table_args__ = (UniqueConstraint("cut_id", "tutor_id",
                                       name="uq_cut_tutor_approvals_cut_tutor"),
                      MYSQL_TABLE_ARGS)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    cut_id: Mapped[int] = mapped_column(IdType, ForeignKey("pay_cuts.id", ondelete="RESTRICT"),
                                        nullable=False)
    tutor_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                          nullable=False)
    approved_by: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                             nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    approved_sessions: Mapped[int] = mapped_column(USmallIntType, nullable=False)
    deferred_sessions: Mapped[int] = mapped_column(USmallIntType, nullable=False)


class InvoiceStatus(StrEnum):
    GENERADA = "GENERADA"
    FIRMADA_SUBIDA = "FIRMADA_SUBIDA"
    RECHAZADA = "RECHAZADA"
    APROBADA_PAGO = "APROBADA_PAGO"
    PAGADA = "PAGADA"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


INVOICE_TRANSITIONS: dict[str, frozenset[InvoiceStatus]] = {
    "upload_signed": frozenset({InvoiceStatus.GENERADA, InvoiceStatus.RECHAZADA}),
    "reject": frozenset({InvoiceStatus.FIRMADA_SUBIDA}),
    "accept": frozenset({InvoiceStatus.FIRMADA_SUBIDA}),
    "mark_paid": frozenset({InvoiceStatus.APROBADA_PAGO}),
}

REASON_MIN, REASON_MAX = 10, 500


class SessionAmounts(Protocol):
    fee_amount: Decimal
    applied_transport: Decimal
    materials_amount: Decimal


def validate_reason(reason: str | None) -> str:
    text = " ".join((reason or "").split())
    if not REASON_MIN <= len(text) <= REASON_MAX:
        raise BusinessRuleViolation(
            f"El motivo debe tener entre {REASON_MIN} y {REASON_MAX} caracteres.",
            code="INVALID_REASON", fields={"reason": "Motivo inválido."})
    return text


class TutorInvoice(TimestampMixin, Base):
    """Cuenta de cobro del tutor por corte (data-model.md §3.12, §4.2)."""

    __tablename__ = "tutor_invoices"
    __table_args__ = (
        UniqueConstraint("cut_id", "tutor_id", name="uq_tutor_invoices_cut_tutor"),
        CheckConstraint("total = fees_subtotal + transport_subtotal + materials_subtotal",
                        name="total_sum"),
        CheckConstraint("(status = 'PAGADA') = (disbursement_date IS NOT NULL)",
                        name="paid_date"),
        Index("ix_inv_status", "status"),
        Index("ix_inv_tutor", "tutor_id", "cut_id"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    number: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    cut_id: Mapped[int] = mapped_column(IdType, ForeignKey("pay_cuts.id", ondelete="RESTRICT"),
                                        nullable=False)
    tutor_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                          nullable=False)
    tutor_full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    tutor_document_number: Mapped[str] = mapped_column(String(20), nullable=False)
    fees_subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False)
    transport_subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False)
    materials_subtotal: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total: Mapped[Decimal] = mapped_column(Money, nullable=False)
    status: Mapped[InvoiceStatus] = mapped_column(_enum(InvoiceStatus, "invoice_status"),
                                                  nullable=False)
    generated_pdf_path: Mapped[str] = mapped_column(String(255), nullable=False)
    approved_by: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                       ondelete="RESTRICT"),
                                                    nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    paid_by: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                   ondelete="RESTRICT"),
                                                nullable=True)
    disbursement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    paid_marked_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    version: Mapped[int] = mapped_column(UIntType, nullable=False)

    __mapper_args__ = {"version_id_col": version}

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("status", InvoiceStatus.GENERADA)
        kwargs.setdefault("version", 1)
        super().__init__(**kwargs)

    @classmethod
    def generate(cls, *, number: str, cut_id: int, tutor_id: int, tutor_full_name: str,
                 tutor_document_number: str, sessions: Iterable[SessionAmounts]) -> TutorInvoice:
        items = list(sessions)
        if not items:
            raise BusinessRuleViolation("No hay clases aprobadas para la cuenta de cobro.",
                                        code="NO_APPROVED_SESSIONS")
        fees = to_money(sum((s.fee_amount for s in items), Decimal(0)))
        transport = to_money(sum((s.applied_transport for s in items), Decimal(0)))
        materials = to_money(sum((s.materials_amount for s in items), Decimal(0)))
        return cls(number=number, cut_id=cut_id, tutor_id=tutor_id,
                   tutor_full_name=tutor_full_name, tutor_document_number=tutor_document_number,
                   fees_subtotal=fees, transport_subtotal=transport, materials_subtotal=materials,
                   total=to_money(fees + transport + materials), generated_pdf_path="",
                   status=InvoiceStatus.GENERADA)

    def _guard(self, action: str) -> None:
        if self.status not in INVOICE_TRANSITIONS[action]:
            raise InvalidStateTransition(
                f"No se puede realizar esta acción sobre una cuenta de cobro en estado "
                f"{self.status}.")

    def upload_signed(self) -> None:
        self._guard("upload_signed")
        self.status = InvoiceStatus.FIRMADA_SUBIDA

    def reject(self, reason: str) -> str:
        self._guard("reject")
        text = validate_reason(reason)
        self.status = InvoiceStatus.RECHAZADA
        return text

    def accept(self, by: int, now: datetime) -> None:
        self._guard("accept")
        self.status = InvoiceStatus.APROBADA_PAGO
        self.approved_by = by
        self.approved_at = now

    def mark_paid(self, by: int, disbursement_date: date, today: date, now: datetime) -> None:
        self._guard("mark_paid")
        if disbursement_date > today:
            raise BusinessRuleViolation("La fecha de desembolso no puede ser futura.",
                                        code="INVALID_DISBURSEMENT_DATE",
                                        fields={"disbursement_date": "No puede ser futura."})
        self.status = InvoiceStatus.PAGADA
        self.paid_by = by
        self.disbursement_date = disbursement_date
        self.paid_marked_at = now

    @property
    def can_upload(self) -> bool:
        return self.status in INVOICE_TRANSITIONS["upload_signed"]


class SignedFile(Base):
    """Historial de cargas del PDF firmado (FR-037)."""

    __tablename__ = "invoice_signed_files"
    __table_args__ = (
        CheckConstraint("(review_status = 'REJECTED') = (rejection_reason IS NOT NULL)",
                        name="rejection_reason"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    invoice_id: Mapped[int] = mapped_column(IdType, ForeignKey("tutor_invoices.id",
                                                               ondelete="RESTRICT"),
                                            nullable=False, index=True)
    storage_path: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(UIntType, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    uploaded_by: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                             nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    review_status: Mapped[ReviewStatus] = mapped_column(_enum(ReviewStatus, "review_status"),
                                                        nullable=False,
                                                        default=ReviewStatus.PENDING)
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                       ondelete="RESTRICT"),
                                                    nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("review_status", ReviewStatus.PENDING)
        super().__init__(**kwargs)

    def review(self, accepted: bool, by: int, now: datetime, reason: str | None = None) -> None:
        self.review_status = ReviewStatus.ACCEPTED if accepted else ReviewStatus.REJECTED
        self.rejection_reason = None if accepted else reason
        self.reviewed_by = by
        self.reviewed_at = now


class Sequence(Base):
    """Consecutivos (p. ej. `invoice-2026`), leídos con SELECT … FOR UPDATE."""

    __tablename__ = "sequences"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    next_value: Mapped[int] = mapped_column(UIntType, nullable=False)
