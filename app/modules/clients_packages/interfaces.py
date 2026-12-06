"""Contratos del módulo clients_packages."""

from __future__ import annotations

import builtins
from abc import abstractmethod
from datetime import date

from app.modules.clients_packages.models import (
    Client,
    DebtSettlement,
    Guardian,
    HourPackage,
    PackageStatus,
    Student,
)
from app.shared.interfaces import IRepository


class IClientRepository(IRepository[Client]):
    @abstractmethod
    def list(self, q: str | None = None, active: bool | None = None) -> list[Client]: ...

    @abstractmethod
    def get_by_document(self, document_number: str) -> Client | None: ...


class IGuardianRepository(IRepository[Guardian]):
    @abstractmethod
    def list_for_client(self, client_id: int) -> list[Guardian]: ...


class IStudentRepository(IRepository[Student]):
    @abstractmethod
    def list_for_client(self, client_id: int) -> list[Student]: ...

    @abstractmethod
    def get_many(self, ids: list[int]) -> list[Student]: ...


class IPackageRepository(IRepository[HourPackage]):
    @abstractmethod
    def get_for_update(self, package_id: int) -> HourPackage | None:
        """Obtiene el paquete con bloqueo de fila (SELECT … FOR UPDATE)."""

    @abstractmethod
    def list(
        self,
        client_id: int | None = None,
        status: PackageStatus | None = None,
        alert: bool | None = None,
    ) -> list[HourPackage]: ...

    @abstractmethod
    def list_alerts(self) -> builtins.list[HourPackage]: ...

    @abstractmethod
    def list_for_tutor(
        self, tutor_id: int, active_only: bool = True
    ) -> builtins.list[HourPackage]: ...

    @abstractmethod
    def created_between(self, start: date, end: date) -> builtins.list[HourPackage]: ...


class IDebtSettlementRepository(IRepository[DebtSettlement]):
    @abstractmethod
    def list_for_package(self, package_id: int) -> list[DebtSettlement]: ...

    @abstractmethod
    def extra_charges_between(self, start: date, end: date) -> list[DebtSettlement]: ...
