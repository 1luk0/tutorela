"""Contratos del módulo billing_cuts."""

from __future__ import annotations

import builtins
from abc import ABC, abstractmethod
from datetime import date

from app.modules.billing_cuts.models import (
    CutTutorApproval,
    InvoiceStatus,
    PayCut,
    SignedFile,
    TutorInvoice,
)
from app.shared.interfaces import IRepository


class IPayCutRepository(IRepository[PayCut]):
    @abstractmethod
    def covering(self, day: date) -> PayCut | None:
        """Corte cuyo periodo contiene la fecha."""

    @abstractmethod
    def latest_before(self, day: date) -> PayCut | None:
        """Último corte con fecha de corte anterior a la fecha."""

    @abstractmethod
    def next_after(self, cut: PayCut) -> PayCut | None: ...

    @abstractmethod
    def list_open(self) -> list[PayCut]: ...

    @abstractmethod
    def list_by_year(self, year: int) -> list[PayCut]: ...


class IApprovalRepository(IRepository[CutTutorApproval]):
    @abstractmethod
    def get_by_cut_tutor(self, cut_id: int, tutor_id: int) -> CutTutorApproval | None: ...

    @abstractmethod
    def list_for_cut(self, cut_id: int) -> list[CutTutorApproval]: ...


class IInvoiceRepository(IRepository[TutorInvoice]):
    @abstractmethod
    def get_for_update(self, invoice_id: int) -> TutorInvoice | None: ...

    @abstractmethod
    def get_by_cut_tutor(self, cut_id: int, tutor_id: int) -> TutorInvoice | None: ...

    @abstractmethod
    def list(self, status: InvoiceStatus | None = None, cut_id: int | None = None,
             tutor_id: int | None = None) -> list[TutorInvoice]: ...

    @abstractmethod
    def paid_between(self, start: date, end: date) -> builtins.list[TutorInvoice]: ...

    @abstractmethod
    def unpaid(self) -> builtins.list[TutorInvoice]: ...


class ISignedFileRepository(IRepository[SignedFile]):
    @abstractmethod
    def list_for_invoice(self, invoice_id: int) -> list[SignedFile]: ...


class ISequenceRepository(ABC):
    @abstractmethod
    def next_value(self, name: str) -> int:
        """Devuelve el siguiente valor del consecutivo, bloqueando la fila (FOR UPDATE)."""
