"""Composición de dependencias (research.md R-10).

`AppServices` contiene los singletons de la aplicación; `Container` arma por request el grafo
de servicios sobre una única sesión SQLAlchemy (Unit of Work). Es el único lugar que conoce
las implementaciones concretas (repositorios, almacenamiento, PDF).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.audit import AuditLogger
from app.core.config import Settings
from app.core.database import Database
from app.core.security.jwt import JwtService
from app.core.security.passwords import PasswordHasher
from app.shared.dates import Clock
from app.shared.interfaces import IFileStorage, IPdfGenerator


@dataclass
class AppServices:
    settings: Settings
    db: Database
    storage: IFileStorage
    pdf: IPdfGenerator
    clock: Any = field(default_factory=Clock)
    hasher: PasswordHasher = field(default_factory=PasswordHasher)

    def __post_init__(self) -> None:
        from app.modules.auth.rate_limiter import LoginRateLimiter

        self.jwt = JwtService(self.settings.secret_key, self.settings.access_token_hours)
        self.login_limiter = LoginRateLimiter(self.settings.login_max_attempts,
                                              self.settings.login_window_minutes,
                                              now=self.clock.now_utc)


class Container:
    def __init__(self, app: AppServices, session: Session, ip: str | None = None) -> None:
        self.app = app
        self.session = session
        self.ip = ip

    @property
    def clock(self) -> Any:
        return self.app.clock

    @cached_property
    def audit(self) -> AuditLogger:
        return AuditLogger(self.session, self.ip)

    # ---------------- users / auth ----------------
    @cached_property
    def users(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.users.repositories import SqlUserRepository
        from app.modules.users.services import UserService

        return UserService(SqlUserRepository(self.session), self.app.hasher, self.audit,
                           now=self.clock.now_utc)

    @cached_property
    def auth(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.auth.services import AuthService

        return AuthService(self.users, self.app.jwt, self.app.login_limiter)

    # ---------------- settings / notifications ----------------
    @cached_property
    def settings(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.settings.repositories import SqlSettingRepository
        from app.modules.settings.services import SettingsService

        return SettingsService(SqlSettingRepository(self.session), self.audit,
                               now=self.clock.now_utc)

    @cached_property
    def notifications(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.notifications.repositories import SqlNotificationRepository
        from app.modules.notifications.services import NotificationService

        return NotificationService(SqlNotificationRepository(self.session), self.users,
                                   now=self.clock.now_utc)

    # ---------------- clients / packages ----------------
    @cached_property
    def clients(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.clients_packages.repositories import (
            SqlClientRepository,
            SqlGuardianRepository,
        )
        from app.modules.clients_packages.services import ClientService

        return ClientService(SqlClientRepository(self.session),
                             SqlGuardianRepository(self.session), self.audit)

    @cached_property
    def students(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.clients_packages.repositories import (
            SqlClientRepository,
            SqlGuardianRepository,
            SqlStudentRepository,
        )
        from app.modules.clients_packages.services import StudentService

        return StudentService(SqlStudentRepository(self.session),
                              SqlClientRepository(self.session),
                              SqlGuardianRepository(self.session), self.app.storage,
                              self.settings, self.audit, clock=self.clock)

    @cached_property
    def packages(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.clients_packages.repositories import (
            SqlClientRepository,
            SqlDebtSettlementRepository,
            SqlPackageRepository,
            SqlStudentRepository,
        )
        from app.modules.clients_packages.services import PackageService

        return PackageService(SqlPackageRepository(self.session),
                              SqlDebtSettlementRepository(self.session),
                              SqlClientRepository(self.session),
                              SqlStudentRepository(self.session), self.settings, self.users,
                              self.notifications, self.audit, clock=self.clock)

    # ---------------- cuts / sessions / billing ----------------
    @cached_property
    def cut_calendar(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.repositories import SqlPayCutRepository
        from app.modules.billing_cuts.services import CutCalendarService

        return CutCalendarService(SqlPayCutRepository(self.session), self.settings, self.clock)

    @cached_property
    def cut_query(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.services import CutQueryAdapter

        return CutQueryAdapter(self.cut_calendar)

    @cached_property
    def sessions(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.sessions.repositories import SqlSessionRepository
        from app.modules.sessions.services import SessionService

        return SessionService(SqlSessionRepository(self.session), self.packages, self.settings,
                              self.cut_query, self.notifications, self.users, self.audit,
                              clock=self.clock)

    @cached_property
    def invoices(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.repositories import (
            SqlInvoiceRepository,
            SqlSequenceRepository,
            SqlSignedFileRepository,
        )
        from app.modules.billing_cuts.services import InvoiceService

        return InvoiceService(SqlInvoiceRepository(self.session),
                              SqlSignedFileRepository(self.session),
                              SqlSequenceRepository(self.session), self.cut_calendar,
                              self.sessions, self.users, self.settings, self.notifications,
                              self.app.pdf, self.app.storage, self.audit, clock=self.clock)

    @cached_property
    def cuts(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.billing_cuts.repositories import SqlApprovalRepository
        from app.modules.billing_cuts.services import CutService

        return CutService(self.cut_calendar, SqlApprovalRepository(self.session), self.sessions,
                          self.invoices, self.users, self.audit, clock=self.clock)

    @cached_property
    def dashboard(self):  # type: ignore[no-untyped-def]  # noqa: ANN201
        from app.modules.dashboard.services import DashboardService

        return DashboardService(self.packages, self.invoices, self.sessions, self.cut_calendar,
                                self.users, self.settings, self.clients)


def get_container(request: Request) -> Container:
    container: Container = request.state.container
    return container
