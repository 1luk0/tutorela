"""Casos de uso de clases: registro (US2), correcciones (FR-021) y auditoría (US4)."""

from __future__ import annotations

import builtins
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from typing import Any

from app.core.audit import IAuditLogger
from app.core.exceptions import (
    BusinessRuleViolation,
    DomainError,
    NotFound,
    PermissionDenied,
    StaleVersion,
)
from app.core.security.rbac import Permission, Principal
from app.modules.clients_packages.services import PackageService
from app.modules.notifications.schemas import NotificationType
from app.modules.notifications.services import NotificationService
from app.modules.sessions.fee_calculator import FeeBreakdown, FeeCalculator, Modality
from app.modules.sessions.interfaces import CutQueryPort, ISessionRepository
from app.modules.sessions.models import CheckKind, SessionStatus, TutoringSession
from app.modules.sessions.schemas import (
    ApprovalOutcome,
    ChecksUpdate,
    CutRef,
    FeeQuote,
    HoursSummary,
    RegistrationResult,
    SessionCreate,
    SessionDTO,
    SessionUpdate,
    SessionView,
    UnbilledSummary,
)
from app.modules.settings.schemas import SettingsSnapshot
from app.modules.settings.services import SettingsService
from app.modules.users.services import UserService
from app.shared.dates import format_date
from app.shared.money import format_cop, to_money

OPEN_STATUSES = [SessionStatus.PENDIENTE_AUDITORIA, SessionStatus.APLAZADA]
MIN_REASON = 5


class SessionService:
    def __init__(
        self,
        sessions: ISessionRepository,
        packages: PackageService,
        settings: SettingsService,
        cut_query: CutQueryPort,
        notifications: NotificationService,
        users: UserService,
        audit: IAuditLogger,
        clock: Any,
        calculator: FeeCalculator | None = None,
    ) -> None:
        self._sessions = sessions
        self._packages = packages
        self._settings = settings
        self._cuts = cut_query
        self._notifications = notifications
        self._users = users
        self._audit = audit
        self._clock = clock
        self._calc = calculator or FeeCalculator()

    # ---------------- registro (tutor) ----------------
    def form_options(self, actor: Principal) -> dict[str, Any]:
        actor.require(Permission.REGISTER_SESSIONS)
        snap = self._settings.snapshot()
        today = self._clock.today()
        cut = self._cuts.cut_for_registration(today, today)
        return {
            "packages": self._packages.options_for_tutor(actor.id),
            "settings": snap,
            "cut": cut,
            "today": today,
        }

    def quote(
        self,
        actor: Principal,
        package_id: int | None,
        duration_minutes: int,
        modality: Modality,
        materials: Decimal,
    ) -> FeeQuote:
        """Cálculo en vivo para el formulario; no lanza por tope, lo informa."""
        actor.require(Permission.REGISTER_SESSIONS)
        is_group = False
        if package_id:
            is_group = self._packages.get_for_tutor(package_id, actor.id).is_group
        snap = self._settings.snapshot()
        error = None
        try:
            fees = self._calc.calculate(
                is_group=is_group,
                duration_minutes=duration_minutes,
                modality=modality,
                materials_amount=materials,
                snapshot=snap,
            )
        except DomainError as exc:
            error = exc.message
            fees = self._calc.calculate(
                is_group=is_group,
                duration_minutes=duration_minutes,
                modality=modality,
                materials_amount=materials,
                snapshot=snap,
                enforce_cap=False,
            )
        return FeeQuote(
            hourly_rate=fees.hourly_rate,
            transport=fees.transport,
            max_materials=fees.max_materials,
            materials_amount=fees.materials_amount,
            fee_amount=fees.fee_amount,
            total_amount=fees.total_amount,
            error=error,
        )

    def cut_preview(self, session_date: date) -> tuple[CutRef, bool]:
        """Corte al que iría una clase de esa fecha y si queda en el corte siguiente."""
        today = self._clock.today()
        cut = self._cuts.cut_for_registration(min(session_date, today), today)
        return cut, session_date < cut.period_start

    def register(self, actor: Principal, data: SessionCreate) -> RegistrationResult:
        actor.require(Permission.REGISTER_SESSIONS)
        today = self._clock.today()
        package = self._packages.get_for_tutor(data.package_id, actor.id)
        if not package.is_active:
            raise BusinessRuleViolation(
                "El paquete está cerrado.",
                code="PACKAGE_CLOSED",
                fields={"package_id": "Paquete cerrado."},
            )
        fees = self._fees(
            package.is_group,
            data.duration_minutes,
            data.modality,
            data.materials_amount,
            self._settings.snapshot(),
        )
        cut = self._cuts.cut_for_registration(data.session_date, today)
        session = TutoringSession.register(
            tutor_id=actor.id,
            package_id=package.id,
            cut_id=cut.id,
            session_date=data.session_date,
            duration_minutes=data.duration_minutes,
            modality=data.modality,
            fees=fees,
            today=today,
        )
        self._sessions.add(session)
        consumed = self._packages.consume(package.id, data.duration_minutes)
        self._audit.record(
            actor_id=actor.id,
            action="SESSION_REGISTERED",
            entity_type="session",
            entity_id=session.id,
            after=session.snapshot(),
        )
        return RegistrationResult(
            session=SessionDTO.model_validate(session),
            cut_id=cut.id,
            cut_date=cut.cut_date,
            deferred_to_next=data.session_date < cut.period_start,
            package_balance_minutes=consumed.balance_minutes,
            debt_alert=consumed.debt_alert_active,
        )

    # ---------------- consulta ----------------
    def get(self, actor: Principal, session_id: int) -> SessionDTO:
        return SessionDTO.model_validate(self._visible(actor, session_id))

    def list_for_tutor(self, actor: Principal, cut_id: int | None = None) -> list[SessionView]:
        actor.require(Permission.VIEW_OWN_SESSIONS)
        items = self._sessions.list_by_tutor(actor.id, cut_id)
        return self._views(actor, items)

    def list(
        self,
        actor: Principal,
        cut_id: int | None = None,
        tutor_id: int | None = None,
        status: SessionStatus | None = None,
    ) -> list[SessionDTO]:
        if actor.can(Permission.VIEW_ALL_SESSIONS):
            if cut_id is None and tutor_id is None:
                raise BusinessRuleViolation("Indica un corte o un tutor.", code="FILTER_REQUIRED")
            statuses = [status] if status else None
            items = (
                self._sessions.list_by_cut(cut_id, tutor_id, statuses)
                if cut_id
                else self._sessions.list_by_tutor(tutor_id or 0, None, statuses)
            )
        else:
            actor.require(Permission.VIEW_OWN_SESSIONS)
            items = self._sessions.list_by_tutor(actor.id, cut_id, [status] if status else None)
        return [SessionDTO.model_validate(s) for s in items]

    def views_for(
        self, actor: Principal, sessions: builtins.list[SessionDTO]
    ) -> builtins.list[SessionView]:
        items = [self._sessions.get(s.id) for s in sessions]
        return self._views(actor, [s for s in items if s is not None])

    # ---------------- corrección (FR-021) ----------------
    def edit(self, actor: Principal, session_id: int, data: SessionUpdate) -> SessionDTO:
        session = self._for_update(actor, session_id)
        if session.version != data.version:
            raise StaleVersion()
        by_auditor = self._check_modify(actor, session, data.reason)
        package = self._packages.ref(session.package_id)
        snapshot = (
            self._settings.snapshot(session.created_at)
            if session.created_at
            else self._settings.snapshot()
        )
        fees = self._fees(
            package.is_group, data.duration_minutes, data.modality, data.materials_amount, snapshot
        )
        if data.session_date > self._cuts.get(session.cut_id).cut_date:
            raise BusinessRuleViolation(
                "La fecha no puede ser posterior a la fecha de corte.", code="INVALID_SESSION_DATE"
            )
        before = session.snapshot()
        diff = data.duration_minutes - session.duration_minutes
        session.edit(
            session_date=data.session_date,
            duration_minutes=data.duration_minutes,
            modality=data.modality,
            fees=fees,
            today=self._clock.today(),
        )
        if diff > 0:
            self._packages.consume(session.package_id, diff)
        elif diff < 0:
            self._packages.restore(session.package_id, -diff)
        self._audit.record(
            actor_id=actor.id,
            action="SESSION_CORRECTED" if by_auditor else "SESSION_EDITED",
            entity_type="session",
            entity_id=session.id,
            before=before,
            after=session.snapshot(),
            reason=data.reason,
        )
        if by_auditor:
            self._notifications.notify(
                [session.tutor_id],
                NotificationType.SESSION_CORRECTED,
                "Clase corregida",
                f"Tu clase del {format_date(session.session_date)} fue corregida. Motivo: "
                f"{data.reason}. Nuevo total: {format_cop(session.total_amount)}.",
                link_path="/tutor/clases",
                created_by=actor.id,
            )
        return SessionDTO.model_validate(session)

    def delete(self, actor: Principal, session_id: int, reason: str | None = None) -> None:
        session = self._for_update(actor, session_id)
        by_auditor = self._check_modify(actor, session, reason)
        before = session.snapshot()
        session.delete(self._clock.now_utc())
        self._packages.restore(session.package_id, session.duration_minutes)
        self._audit.record(
            actor_id=actor.id,
            action="SESSION_DELETED",
            entity_type="session",
            entity_id=session.id,
            before=before,
            reason=reason,
        )
        if by_auditor:
            self._notifications.notify(
                [session.tutor_id],
                NotificationType.SESSION_CORRECTED,
                "Clase eliminada",
                f"Tu clase del {format_date(session.session_date)} fue eliminada. Motivo: "
                f"{reason}.",
                link_path="/tutor/clases",
                created_by=actor.id,
            )

    # ---------------- auditoría (US4) ----------------
    def set_checks(self, actor: Principal, session_id: int, data: ChecksUpdate) -> SessionDTO:
        actor.require(Permission.AUDIT_SESSIONS)
        session = self._sessions.get_for_update(session_id)
        if session is None:
            raise NotFound("La clase no existe.")
        if data.version is not None and data.version != session.version:
            raise StaleVersion()
        cut = self._cuts.get(session.cut_id)
        if not cut.is_open or self._clock.now_utc() > cut.approval_deadline:
            raise BusinessRuleViolation(
                "El corte de esta clase ya está cerrado.", code="CUT_CLOSED"
            )
        now = self._clock.now_utc()
        changed = [
            kind.value
            for kind, value in (
                (CheckKind.PLANNING, data.planning_verified),
                (CheckKind.FEEDBACK, data.feedback_verified),
            )
            if session.set_check(kind, value, actor.id, now)
        ]
        if changed:
            self._audit.record(
                actor_id=actor.id,
                action="SESSION_CHECKS_SET",
                entity_type="session",
                entity_id=session.id,
                after={"planning": data.planning_verified, "feedback": data.feedback_verified},
            )
        return SessionDTO.model_validate(session)

    def list_for_cut(self, cut_id: int, tutor_id: int | None = None) -> builtins.list[SessionDTO]:
        return [SessionDTO.model_validate(s) for s in self._sessions.list_by_cut(cut_id, tutor_id)]

    def approve_and_defer(
        self,
        cut_id: int,
        tutor_id: int,
        next_cut_id: int,
        invoice_id_provider: Callable[[builtins.list[SessionDTO]], int],
    ) -> ApprovalOutcome:
        """Aprueba las clases listas (con factura) y aplaza las demás al corte siguiente."""
        pending = self._sessions.list_by_cut(cut_id, tutor_id, OPEN_STATUSES)
        ready = [s for s in pending if s.is_ready]
        rest = [s for s in pending if not s.is_ready]
        approved: list[SessionDTO] = []
        if ready:
            invoice_id = invoice_id_provider([SessionDTO.model_validate(s) for s in ready])
            for s in ready:
                s.approve(invoice_id)
            approved = [SessionDTO.model_validate(s) for s in ready]
        for s in rest:
            s.defer(next_cut_id)
        return ApprovalOutcome(approved=approved, deferred=len(rest))

    def defer_pending(self, cut_id: int, next_cut_id: int) -> int:
        pending = self._sessions.list_by_cut(cut_id, None, OPEN_STATUSES)
        for s in pending:
            s.defer(next_cut_id)
        return len(pending)

    def settle_sessions(self, invoice_id: int) -> int:
        items = self._sessions.list_by_invoice(invoice_id)
        for s in items:
            s.settle()
        return len(items)

    def sessions_for_invoice(self, invoice_id: int) -> builtins.list[SessionDTO]:
        return [SessionDTO.model_validate(s) for s in self._sessions.list_by_invoice(invoice_id)]

    def tutors_with_sessions(self, cut_id: int) -> set[int]:
        return {s.tutor_id for s in self._sessions.list_by_cut(cut_id)}

    def unbilled_summary(self) -> UnbilledSummary:
        """Clases dictadas que aún no están en una cuenta de cobro: costo futuro estimado."""
        open_items = [s for s in self._sessions.list_between(date(2000, 1, 1),
                                                            date(9999, 12, 31))
                      if s.status in OPEN_STATUSES]
        return UnbilledSummary(
            count=len(open_items),
            amount=to_money(sum((s.total_amount for s in open_items), Decimal(0))),
            pending_audit=sum(1 for s in open_items
                              if s.status is SessionStatus.PENDIENTE_AUDITORIA),
            deferred=sum(1 for s in open_items if s.status is SessionStatus.APLAZADA))

    def hours_summary(self, start: date, end: date) -> HoursSummary:
        items = self._sessions.list_between(start, end)
        approved = {SessionStatus.APROBADA, SessionStatus.LIQUIDADA}
        by_tutor: dict[int, int] = {}
        for s in items:
            by_tutor[s.tutor_id] = by_tutor.get(s.tutor_id, 0) + s.duration_minutes
        return HoursSummary(
            by_tutor=by_tutor,
            total_minutes=sum(s.duration_minutes for s in items),
            approved_minutes=sum(s.duration_minutes for s in items if s.status in approved),
            pending_minutes=sum(s.duration_minutes for s in items if s.status not in approved),
            sessions_count=len(items),
        )

    def package_labels(self, package_ids: builtins.list[int]) -> dict[int, str]:
        return self._packages.labels(package_ids)

    # ---------------- internos ----------------
    def _fees(
        self,
        is_group: bool,
        duration: int,
        modality: Modality,
        materials: Decimal,
        snapshot: SettingsSnapshot,
    ) -> FeeBreakdown:
        return self._calc.calculate(
            is_group=is_group,
            duration_minutes=duration,
            modality=modality,
            materials_amount=materials,
            snapshot=snapshot,
        )

    def _visible(self, actor: Principal, session_id: int) -> TutoringSession:
        session = self._sessions.get(session_id)
        if session is None or (
            not actor.can(Permission.VIEW_ALL_SESSIONS) and session.tutor_id != actor.id
        ):
            raise NotFound("La clase no existe.")
        return session

    def _for_update(self, actor: Principal, session_id: int) -> TutoringSession:
        self._visible(actor, session_id)
        session = self._sessions.get_for_update(session_id)
        if session is None:
            raise NotFound("La clase no existe.")
        return session

    def _cut(self, session: TutoringSession) -> CutRef:
        return self._cuts.get(session.cut_id)

    def _tutor_can_modify(self, actor: Principal, session: TutoringSession) -> bool:
        if session.tutor_id != actor.id:
            return False
        cut = self._cut(session)
        return session.tutor_can_modify(self._clock.today(), cut.registration_deadline, cut.is_open)

    def _check_modify(self, actor: Principal, session: TutoringSession, reason: str | None) -> bool:
        """Devuelve True si la modificación la hace un auditor (exige motivo)."""
        if actor.can(Permission.AUDIT_SESSIONS):
            if not reason or len(reason.strip()) < MIN_REASON:
                raise BusinessRuleViolation(
                    "Indica el motivo de la corrección.",
                    code="REASON_REQUIRED",
                    fields={"reason": "Motivo obligatorio."},
                )
            return True  # la guarda de estado (APROBADA/LIQUIDADA inmutables) la aplica la entidad
        if session.tutor_id != actor.id:
            raise PermissionDenied()
        if not session.is_editable:
            return False  # la entidad lanzará InvalidStateTransition
        if not self._tutor_can_modify(actor, session):
            raise BusinessRuleViolation(
                "Ya no puedes modificar esta clase: tiene verificaciones o venció el plazo de "
                "registro. Pide la corrección al Auxiliar Contable.",
                code="EDIT_WINDOW_CLOSED",
            )
        return False

    def _views(
        self, actor: Principal, items: builtins.list[TutoringSession]
    ) -> builtins.list[SessionView]:
        labels = self._packages.labels([s.package_id for s in items])
        cuts: dict[int, CutRef] = {}
        result = []
        today = self._clock.today()
        for s in items:
            cut = cuts.setdefault(s.cut_id, self._cuts.get(s.cut_id))
            can = (
                s.tutor_id == actor.id
                and s.tutor_can_modify(today, cut.registration_deadline, cut.is_open)
            ) or (actor.can(Permission.AUDIT_SESSIONS) and s.is_editable)
            result.append(
                SessionView(
                    session=SessionDTO.model_validate(s),
                    package_label=labels.get(s.package_id, "—"),
                    can_modify=can,
                )
            )
        return result
