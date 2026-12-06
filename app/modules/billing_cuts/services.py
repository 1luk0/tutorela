"""Servicios de cortes quincenales y cuentas de cobro."""

from __future__ import annotations

import builtins
import hashlib
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Protocol

from app.core.audit import IAuditLogger
from app.core.exceptions import BusinessRuleViolation, Conflict, NotFound
from app.core.security.rbac import Permission, Principal, Role
from app.modules.billing_cuts.interfaces import (
    IApprovalRepository,
    IInvoiceRepository,
    IPayCutRepository,
    ISequenceRepository,
    ISignedFileRepository,
)
from app.modules.billing_cuts.invoice_pdf import InvoicePdfBuilder
from app.modules.billing_cuts.models import (
    CutTutorApproval,
    InvoiceStatus,
    PayCut,
    SignedFile,
    TutorInvoice,
)
from app.modules.billing_cuts.schemas import (
    ApprovalResult,
    CashOutSummary,
    CutAudit,
    ExpenseSummary,
    InvoiceDetail,
    InvoiceDTO,
    InvoiceRef,
    PayCutDTO,
    SignedFileDTO,
    TutorCutSummary,
)
from app.modules.notifications.schemas import NotificationType
from app.modules.notifications.services import NotificationService
from app.modules.sessions.interfaces import CutQueryPort
from app.modules.sessions.schemas import CutRef, SessionDTO, SessionStatus
from app.modules.sessions.services import SessionService
from app.modules.settings.services import SettingsService
from app.modules.users.services import UserService
from app.shared.cut_calendar import CutCalendar, CutPeriod
from app.shared.dates import BOGOTA, format_date, format_datetime
from app.shared.interfaces import IFileStorage, IPdfGenerator
from app.shared.money import format_cop, to_money
from app.shared.storage.upload_validator import PdfUploadValidator

SYSTEM_ACTOR = None  # acciones automáticas (jobs) quedan sin usuario en audit_log


class ClockLike(Protocol):
    def now_utc(self): ...  # type: ignore[no-untyped-def]  # noqa: ANN201

    def today(self) -> date: ...


class CutCalendarService:
    """Crea y consulta los cortes según los parámetros vigentes (CutCalendar)."""

    def __init__(self, cuts: IPayCutRepository, settings: SettingsService,
                 clock: ClockLike) -> None:
        self._cuts = cuts
        self._settings = settings
        self._clock = clock

    def calendar(self) -> CutCalendar:
        snap = self._settings.snapshot()
        return CutCalendar(cut_days=snap.cut_days,
                           registration_offset_days=snap.registration_offset_days,
                           approval_deadline_offset_days=snap.approval_deadline_offset_days,
                           tz=BOGOTA)

    def ensure_cut_for(self, day: date) -> PayCut:
        """Devuelve el corte que contiene la fecha; lo crea si no existe."""
        existing = self._cuts.covering(day)
        if existing:
            return existing
        period = self.calendar().period_for(day)
        start = period.period_start
        previous = self._cuts.latest_before(period.cut_date)
        if previous and previous.period_end >= start:
            # Cambio de días de corte: el nuevo periodo empieza tras el último corte existente.
            start = previous.period_end + timedelta(days=1)
        return self._cuts.add(self._from_period(period, start))

    def ensure_cuts(self) -> tuple[PayCut, PayCut]:
        """Garantiza el corte actual y el siguiente (se llama al arrancar y en los jobs)."""
        current = self.ensure_cut_for(self._clock.today())
        nxt = self.ensure_cut_for(current.period_end + timedelta(days=1))
        return current, nxt

    def next_cut(self, cut: PayCut) -> PayCut:
        return self._cuts.next_after(cut) or self.ensure_cut_for(
            cut.period_end + timedelta(days=1))

    def cut_for_registration(self, session_date: date, today: date) -> PayCut:
        """FR-024: si ya pasó el plazo de registro (o el corte está cerrado), usa el siguiente."""
        cut = self.ensure_cut_for(session_date)
        while not cut.is_registration_open(today):
            cut = self.next_cut(cut)
        return cut

    def get(self, cut_id: int) -> PayCut:
        cut = self._cuts.get(cut_id)
        if cut is None:
            raise NotFound("El corte no existe.")
        return cut

    def current(self) -> PayCut:
        return self.ensure_cut_for(self._clock.today())

    def list_year(self, year: int) -> list[PayCutDTO]:
        return [PayCutDTO.model_validate(c) for c in self._cuts.list_by_year(year)]

    def list_open(self) -> list[PayCut]:
        return self._cuts.list_open()

    @staticmethod
    def _from_period(period: CutPeriod, start: date) -> PayCut:
        return PayCut(period_start=start, period_end=period.cut_date, cut_date=period.cut_date,
                      registration_deadline=period.registration_deadline,
                      approval_deadline=period.approval_deadline)


def to_cut_ref(cut: PayCut) -> CutRef:
    return CutRef(id=cut.id, period_start=cut.period_start, cut_date=cut.cut_date,
                  registration_deadline=cut.registration_deadline,
                  approval_deadline=cut.approval_deadline,
                  is_open=cut.status.value == "OPEN")


class CutQueryAdapter(CutQueryPort):
    """Implementación de CutQueryPort para el módulo sessions."""

    def __init__(self, calendar_service: CutCalendarService) -> None:
        self._svc = calendar_service

    def cut_for_registration(self, session_date: date, today: date) -> CutRef:
        return to_cut_ref(self._svc.cut_for_registration(session_date, today))

    def get(self, cut_id: int) -> CutRef:
        return to_cut_ref(self._svc.get(cut_id))

    def next_cut(self, cut_id: int) -> CutRef:
        return to_cut_ref(self._svc.next_cut(self._svc.get(cut_id)))


class InvoiceService:
    """Cuentas de cobro: generación, firma, revisión y pago (US6)."""

    def __init__(self, invoices: IInvoiceRepository, signed_files: ISignedFileRepository,
                 sequences: ISequenceRepository, cut_calendar: CutCalendarService,
                 sessions: SessionService, users: UserService, settings: SettingsService,
                 notifications: NotificationService, pdf: IPdfGenerator, storage: IFileStorage,
                 audit: IAuditLogger, clock: Any) -> None:
        self._invoices = invoices
        self._files = signed_files
        self._sequences = sequences
        self._cuts = cut_calendar
        self._sessions = sessions
        self._users = users
        self._settings = settings
        self._notifications = notifications
        self._pdf = InvoicePdfBuilder(pdf)
        self._storage = storage
        self._audit = audit
        self._clock = clock
        self._validator = PdfUploadValidator()

    # ---------------- generación (la invoca CutService) ----------------
    def generate(self, cut: PayCut, tutor_id: int, sessions: list[SessionDTO],
                 actor_id: int) -> TutorInvoice:
        if self._invoices.get_by_cut_tutor(cut.id, tutor_id) is not None:
            raise Conflict("Ya existe una cuenta de cobro para este tutor en el corte.",
                           code="INVOICE_EXISTS")
        tutor = self._users.get(tutor_id)
        year = cut.cut_date.year
        number = f"CC-{year}-{self._sequences.next_value(f'invoice-{year}'):06d}"
        invoice = TutorInvoice.generate(number=number, cut_id=cut.id, tutor_id=tutor_id,
                                        tutor_full_name=tutor.full_name,
                                        tutor_document_number=tutor.document_number,
                                        sessions=sessions)
        labels = self._sessions.package_labels([s.package_id for s in sessions])
        content = self._pdf.build(invoice, cut.cut_date, sessions, labels)
        invoice.generated_pdf_path = self._storage.save(content, "invoices", "pdf")
        self._invoices.add(invoice)
        self._audit.record(actor_id=actor_id, action="INVOICE_GENERATED",
                           entity_type="invoice", entity_id=invoice.id,
                           after={"number": number, "total": invoice.total,
                                  "sessions": len(sessions)})
        self._notifications.notify(
            [tutor_id], NotificationType.INVOICE_GENERATED, "Cuenta de cobro generada",
            f"Tu cuenta de cobro {number} del corte {format_date(cut.cut_date)} por "
            f"{format_cop(invoice.total)} está lista. Descárgala, fírmala y súbela.",
            link_path="/tutor/cuentas", created_by=actor_id)
        return invoice

    # ---------------- consulta ----------------
    def list(self, actor: Principal, status: InvoiceStatus | None = None,
             cut_id: int | None = None, tutor_id: int | None = None) -> list[InvoiceDTO]:
        if not actor.can(Permission.VIEW_ALL_INVOICES):
            actor.require(Permission.VIEW_OWN_INVOICES)
            tutor_id = actor.id
        return [InvoiceDTO.model_validate(i) for i in self._invoices.list(status, cut_id,
                                                                          tutor_id)]

    def get(self, actor: Principal, invoice_id: int) -> InvoiceDetail:
        invoice = self._visible(actor, invoice_id)
        return self._detail(invoice)

    def details(self, actor: Principal, status: InvoiceStatus | None = None
                ) -> builtins.list[InvoiceDetail]:
        return [self._detail(self._visible(actor, i.id)) for i in self.list(actor, status)]

    def download_pdf(self, actor: Principal, invoice_id: int) -> tuple[bytes, str]:
        invoice = self._visible(actor, invoice_id)
        return self._storage.open(invoice.generated_pdf_path), f"{invoice.number}.pdf"

    def download_signed(self, actor: Principal, invoice_id: int,
                        file_id: int) -> tuple[bytes, str]:
        invoice = self._visible(actor, invoice_id)
        file = self._files.get(file_id)
        if file is None or file.invoice_id != invoice.id:
            raise NotFound("El archivo no existe.")
        return self._storage.open(file.storage_path), f"{invoice.number}-firmada.pdf"

    # ---------------- firma y revisión ----------------
    def upload_signed(self, actor: Principal, invoice_id: int, content: bytes,
                      filename: str | None) -> InvoiceDetail:
        actor.require(Permission.UPLOAD_SIGNED_INVOICE)
        invoice = self._own_for_update(actor, invoice_id)
        if not invoice.can_upload:
            invoice.upload_signed()  # lanza InvalidStateTransition con el estado actual
        file = self._validator.validate(content, filename, self._settings.snapshot().max_upload_mb)
        path = self._storage.save(file.content, "signed", "pdf")
        invoice.upload_signed()
        self._files.add(SignedFile(invoice_id=invoice.id, storage_path=path,
                                   original_filename=file.original_filename,
                                   size_bytes=len(file.content),
                                   sha256=hashlib.sha256(file.content).hexdigest(),
                                   uploaded_by=actor.id, uploaded_at=self._clock.now_utc()))
        self._audit.record(actor_id=actor.id, action="INVOICE_SIGNED_UPLOADED",
                           entity_type="invoice", entity_id=invoice.id)
        self._notifications.notify_role(
            Role.ACCOUNTANT, NotificationType.MANUAL_NOTICE, "Cuenta de cobro firmada",
            f"{invoice.tutor_full_name} subió la cuenta de cobro firmada {invoice.number}.",
            link_path=f"/cuentas/{invoice.id}", created_by=actor.id)
        return self._detail(invoice)

    def reject(self, actor: Principal, invoice_id: int, reason: str) -> InvoiceDetail:
        actor.require(Permission.REVIEW_INVOICES)
        invoice = self._for_update(invoice_id)
        text = invoice.reject(reason)
        now = self._clock.now_utc()
        current = self._latest_file(invoice.id)
        if current is not None:
            current.review(False, actor.id, now, text)
        self._audit.record(actor_id=actor.id, action="INVOICE_REJECTED", entity_type="invoice",
                           entity_id=invoice.id, reason=text)
        self._notifications.notify(
            [invoice.tutor_id], NotificationType.INVOICE_REJECTED,
            "Cuenta de cobro rechazada",
            f"Tu cuenta de cobro {invoice.number} fue rechazada. Motivo: {text}. Corrígela y "
            f"súbela de nuevo.", link_path="/tutor/cuentas", created_by=actor.id)
        return self._detail(invoice)

    def accept(self, actor: Principal, invoice_id: int) -> InvoiceDetail:
        actor.require(Permission.REVIEW_INVOICES)
        invoice = self._for_update(invoice_id)
        now = self._clock.now_utc()
        invoice.accept(actor.id, now)
        current = self._latest_file(invoice.id)
        if current is not None:
            current.review(True, actor.id, now)
        self._audit.record(actor_id=actor.id, action="INVOICE_ACCEPTED", entity_type="invoice",
                           entity_id=invoice.id)
        return self._detail(invoice)

    def mark_paid(self, actor: Principal, invoice_id: int,
                  disbursement_date: date) -> InvoiceDetail:
        actor.require(Permission.MARK_INVOICE_PAID)
        invoice = self._for_update(invoice_id)
        invoice.mark_paid(actor.id, disbursement_date, self._clock.today(),
                          self._clock.now_utc())
        settled = self._sessions.settle_sessions(invoice.id)
        self._audit.record(actor_id=actor.id, action="INVOICE_PAID", entity_type="invoice",
                           entity_id=invoice.id,
                           after={"disbursement_date": disbursement_date, "sessions": settled})
        self._notifications.notify(
            [invoice.tutor_id], NotificationType.INVOICE_PAID, "Pago realizado",
            f"Tu cuenta de cobro {invoice.number} por {format_cop(invoice.total)} fue pagada "
            f"el {format_date(disbursement_date)}.", link_path="/tutor/cuentas",
            created_by=actor.id)
        return self._detail(invoice)

    # ---------------- dashboard ----------------
    def expense_summary(self, start: date, end: date) -> ExpenseSummary:
        paid = self._invoices.paid_between(start, end)
        unpaid = [i for i in self._invoices.unpaid()
                  if start <= self._cuts.get(i.cut_id).cut_date <= end]
        return ExpenseSummary(paid=to_money(sum((i.total for i in paid), Decimal(0))),
                              paid_count=len(paid),
                              pending=to_money(sum((i.total for i in unpaid), Decimal(0))),
                              pending_count=len(unpaid))

    def cash_out(self, since: date) -> CashOutSummary:
        """Pagado a tutores desde `since` (fecha de desembolso) y cuentas aún sin pagar."""
        paid = self._invoices.paid_between(since, date(9999, 12, 31))
        unpaid = self._invoices.unpaid()
        return CashOutSummary(paid=to_money(sum((i.total for i in paid), Decimal(0))),
                              payable=to_money(sum((i.total for i in unpaid), Decimal(0))),
                              payable_count=len(unpaid),
                              pending_review=self.pending_review_count())

    def pending_review_count(self) -> int:
        return len(self._invoices.list(InvoiceStatus.FIRMADA_SUBIDA))

    # ---------------- internos ----------------
    def _detail(self, invoice: TutorInvoice) -> InvoiceDetail:
        return InvoiceDetail(invoice=InvoiceDTO.model_validate(invoice),
                             cut_date=self._cuts.get(invoice.cut_id).cut_date,
                             files=[SignedFileDTO.model_validate(f)
                                    for f in self._files.list_for_invoice(invoice.id)])

    def _latest_file(self, invoice_id: int) -> SignedFile | None:
        files = self._files.list_for_invoice(invoice_id)
        return files[0] if files else None

    def _visible(self, actor: Principal, invoice_id: int) -> TutorInvoice:
        invoice = self._invoices.get(invoice_id)
        if invoice is None:
            raise NotFound("La cuenta de cobro no existe.")
        if actor.can(Permission.VIEW_ALL_INVOICES):
            return invoice
        actor.require(Permission.VIEW_OWN_INVOICES)
        if invoice.tutor_id != actor.id:
            raise NotFound("La cuenta de cobro no existe.")
        return invoice

    def _for_update(self, invoice_id: int) -> TutorInvoice:
        invoice = self._invoices.get_for_update(invoice_id)
        if invoice is None:
            raise NotFound("La cuenta de cobro no existe.")
        return invoice

    def _own_for_update(self, actor: Principal, invoice_id: int) -> TutorInvoice:
        invoice = self._for_update(invoice_id)
        if invoice.tutor_id != actor.id:
            raise NotFound("La cuenta de cobro no existe.")
        return invoice


class CutService:
    """Auditoría y aprobación del corte quincenal (US4)."""

    def __init__(self, cut_calendar: CutCalendarService, approvals: IApprovalRepository,
                 sessions: SessionService, invoices: InvoiceService, users: UserService,
                 audit: IAuditLogger, clock: Any) -> None:
        self._cuts = cut_calendar
        self._approvals = approvals
        self._sessions = sessions
        self._invoices = invoices
        self._users = users
        self._audit = audit
        self._clock = clock

    def ensure_cuts(self) -> tuple[PayCut, PayCut]:
        return self._cuts.ensure_cuts()

    def list_cuts(self, actor: Principal, year: int | None = None) -> list[PayCutDTO]:
        actor.require(Permission.VIEW_CUTS)
        return self._cuts.list_year(year or self._clock.today().year)

    def current(self, actor: Principal) -> PayCutDTO:
        actor.require(Permission.VIEW_CUTS)
        return PayCutDTO.model_validate(self._cuts.current())

    def audit_summary(self, actor: Principal, cut_id: int) -> CutAudit:
        actor.require(Permission.AUDIT_SESSIONS)
        cut = self._cuts.get(cut_id)
        sessions = self._sessions.list_for_cut(cut.id)
        approvals = {a.tutor_id: a for a in self._approvals.list_for_cut(cut.id)}
        tutor_ids = list(dict.fromkeys([s.tutor_id for s in sessions] + list(approvals)))
        open_statuses = {SessionStatus.PENDIENTE_AUDITORIA.value, SessionStatus.APLAZADA.value}
        rows = []
        for tid in tutor_ids:
            mine = [s for s in sessions if s.tutor_id == tid]
            pending = [s for s in mine if s.status in open_statuses]
            ready = [s for s in pending if s.is_ready]
            approved_rows = [s for s in mine if s.status not in open_statuses]
            user = self._users.find(tid)
            approval = approvals.get(tid)
            rows.append(TutorCutSummary(
                tutor_id=tid, tutor_name=user.full_name if user else f"Tutor {tid}",
                sessions=len(mine), ready=len(ready), incomplete=len(pending) - len(ready),
                previously_deferred=sum(1 for s in mine if s.was_deferred),
                estimated_total=to_money(sum((s.total_amount for s in ready + approved_rows),
                                             Decimal(0))),
                approved=approval is not None,
                approved_at=approval.approved_at if approval else None))
        rows.sort(key=lambda r: (r.approved, r.tutor_name))
        return CutAudit(cut=PayCutDTO.model_validate(cut), tutors=rows,
                        approval_open=cut.is_approval_open(self._clock.now_utc()))

    def approve_tutor(self, actor: Principal, cut_id: int, tutor_id: int) -> ApprovalResult:
        actor.require(Permission.APPROVE_CUTS)
        cut = self._cuts.get(cut_id)
        now = self._clock.now_utc()
        if not cut.is_approval_open(now):
            raise BusinessRuleViolation(
                f"Venció la fecha máxima de aprobación de este corte "
                f"({format_datetime(cut.approval_deadline)}). Las clases pendientes pasan al "
                f"corte siguiente.", code="APPROVAL_DEADLINE_PASSED")
        if self._approvals.get_by_cut_tutor(cut.id, tutor_id) is not None:
            raise Conflict("El corte de este tutor ya fue aprobado.", code="ALREADY_APPROVED")
        next_cut = self._cuts.next_cut(cut)
        generated: list[TutorInvoice] = []

        def provider(ready: list[SessionDTO]) -> int:
            invoice = self._invoices.generate(cut, tutor_id, ready, actor.id)
            generated.append(invoice)
            return invoice.id

        outcome = self._sessions.approve_and_defer(cut.id, tutor_id, next_cut.id, provider)
        self._approvals.add(CutTutorApproval(cut_id=cut.id, tutor_id=tutor_id,
                                             approved_by=actor.id, approved_at=now,
                                             approved_sessions=len(outcome.approved),
                                             deferred_sessions=outcome.deferred))
        self._audit.record(actor_id=actor.id, action="CUT_TUTOR_APPROVED", entity_type="cut",
                           entity_id=cut.id,
                           after={"tutor_id": tutor_id, "approved": len(outcome.approved),
                                  "deferred": outcome.deferred})
        invoice = generated[0] if generated else None
        return ApprovalResult(
            approved_sessions=len(outcome.approved), deferred_sessions=outcome.deferred,
            invoice=InvoiceRef(id=invoice.id, number=invoice.number, total=invoice.total)
            if invoice else None)

    def reminder_due(self) -> list[PayCutDTO]:
        """Cortes abiertos cuyo plazo de registro vence hoy y sin recordatorio enviado."""
        today = self._clock.today()
        return [PayCutDTO.model_validate(c) for c in self._cuts.list_open()
                if c.registration_deadline == today and c.reminder_sent_at is None]

    def mark_reminder_sent(self, cut_id: int) -> None:
        self._cuts.get(cut_id).mark_reminder_sent(self._clock.now_utc())

    def close_expired(self) -> int:
        """FR-028: al vencer la fecha máxima, difiere lo no aprobado y cierra el corte.

        Idempotente; procesa en orden cronológico, incluidos cortes encadenados.
        """
        now = self._clock.now_utc()
        closed = 0
        while True:
            expired = [c for c in self._cuts.list_open() if c.is_expired(now)]
            if not expired:
                return closed
            cut = min(expired, key=lambda c: c.cut_date)
            next_cut = self._cuts.next_cut(cut)
            deferred = self._sessions.defer_pending(cut.id, next_cut.id)
            cut.close(now)
            closed += 1
            self._audit.record(actor_id=SYSTEM_ACTOR, action="CUT_CLOSED", entity_type="cut",
                               entity_id=cut.id, after={"deferred": deferred})
