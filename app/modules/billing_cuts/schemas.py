"""DTOs del módulo billing_cuts."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.billing_cuts.models import InvoiceStatus, ReviewStatus


class PayCutDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    period_start: date
    period_end: date
    cut_date: date
    registration_deadline: date
    approval_deadline: datetime
    status: str


class InvoiceDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    cut_id: int
    tutor_id: int
    tutor_full_name: str
    tutor_document_number: str
    fees_subtotal: Decimal
    transport_subtotal: Decimal
    materials_subtotal: Decimal
    total: Decimal
    status: InvoiceStatus
    approved_at: datetime | None
    disbursement_date: date | None
    created_at: datetime | None = None

    @property
    def can_upload(self) -> bool:
        return self.status in (InvoiceStatus.GENERADA, InvoiceStatus.RECHAZADA)


class SignedFileDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    original_filename: str
    size_bytes: int
    sha256: str
    uploaded_by: int
    uploaded_at: datetime
    review_status: ReviewStatus
    rejection_reason: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None


class InvoiceDetail(BaseModel):
    invoice: InvoiceDTO
    cut_date: date
    files: list[SignedFileDTO]

    @property
    def last_rejection(self) -> str | None:
        rejected = [f for f in self.files if f.review_status is ReviewStatus.REJECTED]
        return rejected[0].rejection_reason if rejected else None

    @property
    def current_file(self) -> SignedFileDTO | None:
        return self.files[0] if self.files else None


class RejectRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class MarkInvoicePaid(BaseModel):
    disbursement_date: date


class InvoiceRef(BaseModel):
    id: int
    number: str
    total: Decimal


class ApprovalResult(BaseModel):
    approved_sessions: int
    deferred_sessions: int
    invoice: InvoiceRef | None


class TutorCutSummary(BaseModel):
    tutor_id: int
    tutor_name: str
    sessions: int
    ready: int
    incomplete: int
    previously_deferred: int
    estimated_total: Decimal
    approved: bool
    approved_at: datetime | None = None


class CutAudit(BaseModel):
    cut: PayCutDTO
    tutors: list[TutorCutSummary]
    approval_open: bool


class CashOutSummary(BaseModel):
    """Pagos a tutores desde una fecha (por fecha de desembolso) y cuentas aún sin pagar."""

    paid: Decimal
    payable: Decimal
    payable_count: int
    pending_review: int


class ExpenseSummary(BaseModel):
    paid: Decimal
    paid_count: int
    pending: Decimal
    pending_count: int
