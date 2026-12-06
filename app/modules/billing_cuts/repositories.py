"""Repositorios SQLAlchemy del módulo billing_cuts."""

from __future__ import annotations

import builtins
from datetime import date

from sqlalchemy import extract, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
    Sequence,
    SignedFile,
    TutorInvoice,
)


class SqlPayCutRepository(IPayCutRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> PayCut | None:
        return self._s.get(PayCut, entity_id)

    def add(self, entity: PayCut) -> PayCut:
        self._s.add(entity)
        self._s.flush()
        return entity

    def covering(self, day: date) -> PayCut | None:
        stmt = select(PayCut).where(PayCut.period_start <= day, PayCut.period_end >= day)
        return self._s.scalar(stmt)

    def latest_before(self, day: date) -> PayCut | None:
        stmt = (select(PayCut).where(PayCut.cut_date < day)
                .order_by(PayCut.cut_date.desc()).limit(1))
        return self._s.scalar(stmt)

    def next_after(self, cut: PayCut) -> PayCut | None:
        stmt = (select(PayCut).where(PayCut.period_start > cut.period_end)
                .order_by(PayCut.period_start).limit(1))
        return self._s.scalar(stmt)

    def list_open(self) -> list[PayCut]:
        stmt = select(PayCut).where(PayCut.status == CutStatus.OPEN).order_by(PayCut.cut_date)
        return list(self._s.scalars(stmt))

    def list_by_year(self, year: int) -> list[PayCut]:
        stmt = (select(PayCut).where(extract("year", PayCut.cut_date) == year)
                .order_by(PayCut.cut_date))
        return list(self._s.scalars(stmt))


class SqlApprovalRepository(IApprovalRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> CutTutorApproval | None:
        return self._s.get(CutTutorApproval, entity_id)

    def add(self, entity: CutTutorApproval) -> CutTutorApproval:
        self._s.add(entity)
        self._s.flush()
        return entity

    def get_by_cut_tutor(self, cut_id: int, tutor_id: int) -> CutTutorApproval | None:
        return self._s.scalar(select(CutTutorApproval).where(
            CutTutorApproval.cut_id == cut_id, CutTutorApproval.tutor_id == tutor_id))

    def list_for_cut(self, cut_id: int) -> list[CutTutorApproval]:
        return list(self._s.scalars(select(CutTutorApproval)
                                    .where(CutTutorApproval.cut_id == cut_id)))


class SqlInvoiceRepository(IInvoiceRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> TutorInvoice | None:
        return self._s.get(TutorInvoice, entity_id)

    def get_for_update(self, invoice_id: int) -> TutorInvoice | None:
        return self._s.scalar(select(TutorInvoice).where(TutorInvoice.id == invoice_id)
                              .with_for_update())

    def add(self, entity: TutorInvoice) -> TutorInvoice:
        self._s.add(entity)
        self._s.flush()
        return entity

    def get_by_cut_tutor(self, cut_id: int, tutor_id: int) -> TutorInvoice | None:
        return self._s.scalar(select(TutorInvoice).where(TutorInvoice.cut_id == cut_id,
                                                         TutorInvoice.tutor_id == tutor_id))

    def list(self, status: InvoiceStatus | None = None, cut_id: int | None = None,
             tutor_id: int | None = None) -> list[TutorInvoice]:
        stmt = select(TutorInvoice)
        if status is not None:
            stmt = stmt.where(TutorInvoice.status == status)
        if cut_id is not None:
            stmt = stmt.where(TutorInvoice.cut_id == cut_id)
        if tutor_id is not None:
            stmt = stmt.where(TutorInvoice.tutor_id == tutor_id)
        return list(self._s.scalars(stmt.order_by(TutorInvoice.id.desc())))

    def paid_between(self, start: date, end: date) -> builtins.list[TutorInvoice]:
        return list(self._s.scalars(select(TutorInvoice).where(
            TutorInvoice.status == InvoiceStatus.PAGADA,
            TutorInvoice.disbursement_date >= start, TutorInvoice.disbursement_date <= end)))

    def unpaid(self) -> builtins.list[TutorInvoice]:
        return list(self._s.scalars(select(TutorInvoice).where(
            TutorInvoice.status != InvoiceStatus.PAGADA)))


class SqlSignedFileRepository(ISignedFileRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> SignedFile | None:
        return self._s.get(SignedFile, entity_id)

    def add(self, entity: SignedFile) -> SignedFile:
        self._s.add(entity)
        self._s.flush()
        return entity

    def list_for_invoice(self, invoice_id: int) -> list[SignedFile]:
        return list(self._s.scalars(select(SignedFile).where(SignedFile.invoice_id == invoice_id)
                                    .order_by(SignedFile.uploaded_at.desc(),
                                              SignedFile.id.desc())))


class SqlSequenceRepository(ISequenceRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def next_value(self, name: str) -> int:
        seq = self._s.scalar(select(Sequence).where(Sequence.name == name).with_for_update())
        if seq is None:
            try:  # otra transacción pudo crearla al mismo tiempo: savepoint y relectura
                with self._s.begin_nested():
                    self._s.add(Sequence(name=name, next_value=1))
            except IntegrityError:
                pass
            seq = self._s.scalar(select(Sequence).where(Sequence.name == name)
                                 .with_for_update())
            assert seq is not None
        value = seq.next_value
        seq.next_value = value + 1
        self._s.flush()
        return value
