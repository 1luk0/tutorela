from __future__ import annotations

from datetime import date

from app.modules.billing_cuts.interfaces import (
    IApprovalRepository,
    IInvoiceRepository,
    IPayCutRepository,
    ISequenceRepository,
    ISignedFileRepository,
)
from app.modules.billing_cuts.models import (
    CutStatus,
    CutTutorApproval,
    InvoiceStatus,
    PayCut,
    SignedFile,
    TutorInvoice,
)
from tests.fakes.infra import InMemoryRepository


class InMemoryPayCutRepository(InMemoryRepository[PayCut], IPayCutRepository):
    def covering(self, day: date) -> PayCut | None:
        return next((c for c in self.items.values()
                     if c.period_start <= day <= c.period_end), None)

    def latest_before(self, day: date) -> PayCut | None:
        cuts = [c for c in self.items.values() if c.cut_date < day]
        return max(cuts, key=lambda c: c.cut_date) if cuts else None

    def next_after(self, cut: PayCut) -> PayCut | None:
        cuts = [c for c in self.items.values() if c.period_start > cut.period_end]
        return min(cuts, key=lambda c: c.period_start) if cuts else None

    def list_open(self) -> list[PayCut]:
        return sorted((c for c in self.items.values() if c.status == CutStatus.OPEN),
                      key=lambda c: c.cut_date)

    def list_by_year(self, year: int) -> list[PayCut]:
        return sorted((c for c in self.items.values() if c.cut_date.year == year),
                      key=lambda c: c.cut_date)


class InMemoryApprovalRepository(InMemoryRepository[CutTutorApproval], IApprovalRepository):
    def get_by_cut_tutor(self, cut_id: int, tutor_id: int) -> CutTutorApproval | None:
        return next((a for a in self.items.values()
                     if a.cut_id == cut_id and a.tutor_id == tutor_id), None)

    def list_for_cut(self, cut_id: int) -> list[CutTutorApproval]:
        return [a for a in self.items.values() if a.cut_id == cut_id]


class InMemoryInvoiceRepository(InMemoryRepository[TutorInvoice], IInvoiceRepository):
    def get_for_update(self, invoice_id: int) -> TutorInvoice | None:
        return self.items.get(invoice_id)

    def get_by_cut_tutor(self, cut_id: int, tutor_id: int) -> TutorInvoice | None:
        return next((i for i in self.items.values()
                     if i.cut_id == cut_id and i.tutor_id == tutor_id), None)

    def list(self, status: InvoiceStatus | None = None, cut_id: int | None = None,
             tutor_id: int | None = None) -> list[TutorInvoice]:
        return sorted((i for i in self.items.values()
                       if (status is None or i.status == status)
                       and (cut_id is None or i.cut_id == cut_id)
                       and (tutor_id is None or i.tutor_id == tutor_id)), key=lambda i: -i.id)

    def paid_between(self, start: date, end: date) -> list[TutorInvoice]:
        return [i for i in self.items.values() if i.status == InvoiceStatus.PAGADA
                and i.disbursement_date and start <= i.disbursement_date <= end]

    def unpaid(self) -> list[TutorInvoice]:
        return [i for i in self.items.values() if i.status != InvoiceStatus.PAGADA]


class InMemorySignedFileRepository(InMemoryRepository[SignedFile], ISignedFileRepository):
    def list_for_invoice(self, invoice_id: int) -> list[SignedFile]:
        return sorted((f for f in self.items.values() if f.invoice_id == invoice_id),
                      key=lambda f: -f.id)


class InMemorySequenceRepository(ISequenceRepository):
    def __init__(self) -> None:
        self.values: dict[str, int] = {}

    def next_value(self, name: str) -> int:
        value = self.values.get(name, 1)
        self.values[name] = value + 1
        return value
