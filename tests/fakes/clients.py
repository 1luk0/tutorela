from __future__ import annotations

from datetime import date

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
    SettlementMethod,
    Student,
)
from tests.fakes.infra import InMemoryRepository


class InMemoryClientRepository(InMemoryRepository[Client], IClientRepository):
    def list(self, q: str | None = None, active: bool | None = None) -> list[Client]:
        items = list(self.items.values())
        if q:
            items = [c for c in items if q.lower() in c.full_name.lower()]
        if active is not None:
            items = [c for c in items if c.is_active == active]
        return sorted(items, key=lambda c: c.full_name)

    def get_by_document(self, document_number: str) -> Client | None:
        return next((c for c in self.items.values() if c.document_number == document_number),
                    None)


class InMemoryGuardianRepository(InMemoryRepository[Guardian], IGuardianRepository):
    def list_for_client(self, client_id: int) -> list[Guardian]:
        return [g for g in self.items.values() if g.client_id == client_id]


class InMemoryStudentRepository(InMemoryRepository[Student], IStudentRepository):
    def list_for_client(self, client_id: int) -> list[Student]:
        return [s for s in self.items.values() if s.client_id == client_id]

    def get_many(self, ids: list[int]) -> list[Student]:
        return [self.items[i] for i in ids if i in self.items]


class InMemoryPackageRepository(InMemoryRepository[HourPackage], IPackageRepository):
    def get_for_update(self, package_id: int) -> HourPackage | None:
        return self.items.get(package_id)

    def list(self, client_id: int | None = None, status: PackageStatus | None = None,
             alert: bool | None = None) -> list[HourPackage]:
        items = list(self.items.values())
        if client_id is not None:
            items = [p for p in items if p.client_id == client_id]
        if status is not None:
            items = [p for p in items if p.status == status]
        if alert is not None:
            items = [p for p in items if p.debt_alert_active == alert]
        return sorted(items, key=lambda p: -p.id)

    def list_alerts(self) -> list[HourPackage]:
        return self.list(alert=True)

    def list_for_tutor(self, tutor_id: int, active_only: bool = True) -> list[HourPackage]:
        return [p for p in self.list() if p.has_tutor(tutor_id)
                and (not active_only or p.is_active)]

    def created_between(self, start: date, end: date) -> list[HourPackage]:
        return [p for p in self.items.values()
                if p.created_at is None or start <= p.created_at.date() <= end]


class InMemoryDebtSettlementRepository(InMemoryRepository[DebtSettlement],
                                       IDebtSettlementRepository):
    def list_for_package(self, package_id: int) -> list[DebtSettlement]:
        return [s for s in self.items.values()
                if package_id in (s.package_id, s.target_package_id)]

    def extra_charges_between(self, start: date, end: date) -> list[DebtSettlement]:
        return [s for s in self.items.values() if s.method is SettlementMethod.EXTRA_CHARGE
                and start <= s.decided_at.date() <= end]
