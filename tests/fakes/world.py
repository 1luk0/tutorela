"""Grafo completo de servicios sobre dobles en memoria (equivalente al Container)."""

from __future__ import annotations

from datetime import date, datetime
from functools import cached_property
from typing import Any

from app.core.audit import InMemoryAuditLogger
from app.core.security.rbac import Principal, Role
from tests.fakes.infra import FakeClock, FakePdfGenerator, InMemoryFileStorage
from tests.fakes.settings import InMemorySettingRepository, seed_settings
from tests.fakes.users import FastHasher, InMemoryUserRepository, make_user


class World:
    def __init__(self, now: datetime = datetime(2026, 5, 10, 15, 0),
                 today: date | None = None, overrides: dict[Any, object] | None = None) -> None:
        from tests.fakes.clients import (
            InMemoryClientRepository,
            InMemoryDebtSettlementRepository,
            InMemoryGuardianRepository,
            InMemoryPackageRepository,
            InMemoryStudentRepository,
        )
        from tests.fakes.cuts import (
            InMemoryApprovalRepository,
            InMemoryInvoiceRepository,
            InMemoryPayCutRepository,
            InMemorySequenceRepository,
            InMemorySignedFileRepository,
        )
        from tests.fakes.notifications import InMemoryNotificationRepository
        from tests.fakes.sessions import InMemorySessionRepository

        self.clock = FakeClock(now, today)
        self.audit = InMemoryAuditLogger()
        self.storage = InMemoryFileStorage()
        self.pdf = FakePdfGenerator()
        self.user_repo = InMemoryUserRepository()
        self.setting_repo = InMemorySettingRepository()
        seed_settings(self.setting_repo, datetime(2026, 1, 1), overrides)
        self.notification_repo = InMemoryNotificationRepository()
        self.client_repo = InMemoryClientRepository()
        self.guardian_repo = InMemoryGuardianRepository()
        self.student_repo = InMemoryStudentRepository()
        self.package_repo = InMemoryPackageRepository()
        self.settlement_repo = InMemoryDebtSettlementRepository()
        self.cut_repo = InMemoryPayCutRepository()
        self.session_repo = InMemorySessionRepository()
        self.approval_repo = InMemoryApprovalRepository()
        self.invoice_repo = InMemoryInvoiceRepository()
        self.signed_repo = InMemorySignedFileRepository()
        self.sequence_repo = InMemorySequenceRepository()
        for attr, repo in list(vars(self).items()):
            if attr.endswith("_repo") and hasattr(repo, "now"):
                repo.now = self.clock.now_utc
        self.owner_user = make_user(self.user_repo, Role.OWNER, "Dueña")
        self.accountant_user = make_user(self.user_repo, Role.ACCOUNTANT, "Luis Auxiliar")
        self.tutor_user = make_user(self.user_repo, Role.TUTOR, "Ana Tutor")
        self.tutor2_user = make_user(self.user_repo, Role.TUTOR, "Pedro Tutor")

    # ---------- actores ----------
    @staticmethod
    def principal(user: Any) -> Principal:
        return Principal(id=user.id, role=user.role, full_name=user.full_name)

    @property
    def owner(self) -> Principal:
        return self.principal(self.owner_user)

    @property
    def accountant(self) -> Principal:
        return self.principal(self.accountant_user)

    @property
    def tutor(self) -> Principal:
        return self.principal(self.tutor_user)

    @property
    def tutor2(self) -> Principal:
        return self.principal(self.tutor2_user)

    # ---------- servicios ----------
    @cached_property
    def users(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.users.services import UserService

        return UserService(self.user_repo, FastHasher(), self.audit,  # type: ignore[arg-type]
                           now=self.clock.now_utc)

    @cached_property
    def settings(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.settings.services import SettingsService

        return SettingsService(self.setting_repo, self.audit, now=self.clock.now_utc)

    @cached_property
    def notifications(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.notifications.services import NotificationService

        return NotificationService(self.notification_repo, self.users, now=self.clock.now_utc)

    @cached_property
    def clients(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.clients_packages.services import ClientService

        return ClientService(self.client_repo, self.guardian_repo, self.audit)

    @cached_property
    def students(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.clients_packages.services import StudentService

        return StudentService(self.student_repo, self.client_repo, self.guardian_repo,
                              self.storage, self.settings, self.audit, clock=self.clock)

    @cached_property
    def packages(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.clients_packages.services import PackageService

        return PackageService(self.package_repo, self.settlement_repo, self.client_repo,
                              self.student_repo, self.settings, self.users, self.notifications,
                              self.audit, clock=self.clock)

    @cached_property
    def cut_calendar(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.services import CutCalendarService

        return CutCalendarService(self.cut_repo, self.settings, self.clock)

    @cached_property
    def cut_query(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.services import CutQueryAdapter

        return CutQueryAdapter(self.cut_calendar)

    @cached_property
    def sessions(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.sessions.services import SessionService

        return SessionService(self.session_repo, self.packages, self.settings, self.cut_query,
                              self.notifications, self.users, self.audit, clock=self.clock)

    @cached_property
    def invoices(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.services import InvoiceService

        return InvoiceService(self.invoice_repo, self.signed_repo, self.sequence_repo,
                              self.cut_calendar, self.sessions, self.users, self.settings,
                              self.notifications, self.pdf, self.storage, self.audit,
                              clock=self.clock)

    @cached_property
    def cuts(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.services import CutService

        return CutService(self.cut_calendar, self.approval_repo, self.sessions, self.invoices,
                          self.users, self.audit, clock=self.clock)

    @cached_property
    def dashboard(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.dashboard.services import DashboardService

        return DashboardService(self.packages, self.invoices, self.sessions, self.cut_calendar,
                                self.users, self.settings, self.clients)

    # ---------- datos de ejemplo ----------
    def make_client(self, name: str = "Familia Pérez") -> Any:
        from app.modules.clients_packages.schemas import ClientCreate

        return self.clients.create(self.owner, ClientCreate(full_name=name, phone="3001234567"))

    def make_student(self, client_id: int, name: str = "Laura Pérez") -> Any:
        from app.modules.clients_packages.schemas import StudentCreate

        return self.students.create(self.owner, client_id, StudentCreate(
            full_name=name, birth_date=date(1999, 1, 1), consent_date=self.clock.today()))

    def make_package(self, minutes: int = 240, group: bool = False,
                     tutor_ids: list[int] | None = None, client: Any = None) -> Any:
        from app.modules.clients_packages.models import PackageType
        from app.modules.clients_packages.schemas import PackageCreate

        client = client or self.make_client()
        students = [self.make_student(client.id, "Laura Pérez")]
        if group:
            students.append(self.make_student(client.id, "Tomás Pérez"))
        return self.packages.create(self.owner, PackageCreate(
            client_id=client.id,
            package_type=PackageType.GROUP if group else PackageType.INDIVIDUAL,
            purchased_minutes=minutes, student_ids=[s.id for s in students],
            tutor_ids=tutor_ids or [self.tutor_user.id]))

    def register(self, package_id: int, duration: int = 120, modality: str = "IN_PERSON",
                 materials: str = "0", day: date | None = None, actor: Principal | None = None
                 ) -> Any:
        from app.modules.sessions.schemas import SessionCreate

        return self.sessions.register(actor or self.tutor, SessionCreate(
            package_id=package_id, session_date=day or self.clock.today(),
            duration_minutes=duration, modality=modality, materials_amount=materials))

    def check(self, session_id: int, planning: bool = True, feedback: bool = True) -> Any:
        from app.modules.sessions.schemas import ChecksUpdate

        return self.sessions.set_checks(self.accountant, session_id, ChecksUpdate(
            planning_verified=planning, feedback_verified=feedback))

    def approved_invoice(self) -> Any:
        """Paquete + 2 clases verificadas + corte aprobado → cuenta de cobro GENERADA."""
        pkg = self.make_package(minutes=600)
        r1 = self.register(pkg.id, duration=120, materials="8000")
        r2 = self.register(pkg.id, duration=90, modality="VIRTUAL")
        self.check(r1.session.id)
        self.check(r2.session.id)
        result = self.cuts.approve_tutor(self.accountant, r1.cut_id, self.tutor_user.id)
        return result.invoice
