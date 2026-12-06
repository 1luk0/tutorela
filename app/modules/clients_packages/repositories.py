"""Repositorios SQLAlchemy del módulo clients_packages (dueño de sus tablas)."""

from __future__ import annotations

import builtins
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.clients_packages.interfaces import (
    IClientRepository,
    IDebtSettlementRepository,
    IGuardianRepository,
    IPackageRepository,
    IStudentRepository,
)
from app.modules.clients_packages.models import (
    Client,
    DebtSettlement,
    Guardian,
    HourPackage,
    PackageStatus,
    PackageTutor,
    SettlementMethod,
    Student,
)


class _SqlRepo:
    model: type

    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int):  # type: ignore[no-untyped-def]  # noqa: ANN201
        return self._s.get(self.model, entity_id)

    def add(self, entity):  # type: ignore[no-untyped-def]  # noqa: ANN001, ANN201
        self._s.add(entity)
        self._s.flush()
        return entity


class SqlClientRepository(_SqlRepo, IClientRepository):
    model = Client

    def list(self, q: str | None = None, active: bool | None = None) -> list[Client]:
        stmt = select(Client)
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(Client.full_name.like(like), Client.document_number.like(like),
                                  Client.phone.like(like)))
        if active is not None:
            stmt = stmt.where(Client.is_active == active)
        return list(self._s.scalars(stmt.order_by(Client.full_name)))

    def get_by_document(self, document_number: str) -> Client | None:
        return self._s.scalar(select(Client).where(Client.document_number == document_number))


class SqlGuardianRepository(_SqlRepo, IGuardianRepository):
    model = Guardian

    def list_for_client(self, client_id: int) -> list[Guardian]:
        return list(self._s.scalars(select(Guardian).where(Guardian.client_id == client_id)
                                    .order_by(Guardian.full_name)))


class SqlStudentRepository(_SqlRepo, IStudentRepository):
    model = Student

    def list_for_client(self, client_id: int) -> list[Student]:
        return list(self._s.scalars(select(Student).where(Student.client_id == client_id)
                                    .order_by(Student.full_name)))

    def get_many(self, ids: list[int]) -> list[Student]:
        if not ids:
            return []
        return list(self._s.scalars(select(Student).where(Student.id.in_(ids))))


class SqlPackageRepository(_SqlRepo, IPackageRepository):
    model = HourPackage

    def get_for_update(self, package_id: int) -> HourPackage | None:
        return self._s.scalar(select(HourPackage).where(HourPackage.id == package_id)
                              .with_for_update().execution_options(populate_existing=True))

    def list(self, client_id: int | None = None, status: PackageStatus | None = None,
             alert: bool | None = None) -> list[HourPackage]:
        stmt = select(HourPackage)
        if client_id is not None:
            stmt = stmt.where(HourPackage.client_id == client_id)
        if status is not None:
            stmt = stmt.where(HourPackage.status == status)
        if alert is not None:
            stmt = stmt.where(HourPackage.debt_alert_active == alert)
        return list(self._s.scalars(stmt.order_by(HourPackage.id.desc())))

    def list_alerts(self) -> builtins.list[HourPackage]:
        return self.list(alert=True)

    def list_for_tutor(self, tutor_id: int, active_only: bool = True) -> builtins.list[HourPackage]:
        stmt = select(HourPackage).join(PackageTutor).where(PackageTutor.tutor_id == tutor_id)
        if active_only:
            stmt = stmt.where(HourPackage.status == PackageStatus.ACTIVE)
        return list(self._s.scalars(stmt.order_by(HourPackage.id.desc())))

    def created_between(self, start: date, end: date) -> builtins.list[HourPackage]:
        lo, hi = datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1),
                                                                     time.min)
        return list(self._s.scalars(select(HourPackage).where(HourPackage.created_at >= lo,
                                                              HourPackage.created_at < hi)))


class SqlDebtSettlementRepository(_SqlRepo, IDebtSettlementRepository):
    model = DebtSettlement

    def list_for_package(self, package_id: int) -> list[DebtSettlement]:
        return list(self._s.scalars(select(DebtSettlement).where(
            or_(DebtSettlement.package_id == package_id,
                DebtSettlement.target_package_id == package_id))
            .order_by(DebtSettlement.decided_at)))

    def extra_charges_between(self, start: date, end: date) -> list[DebtSettlement]:
        lo, hi = datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1),
                                                                     time.min)
        return list(self._s.scalars(select(DebtSettlement).where(
            DebtSettlement.method == SettlementMethod.EXTRA_CHARGE,
            DebtSettlement.decided_at >= lo, DebtSettlement.decided_at < hi)))
