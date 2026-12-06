"""Casos de uso de clientes, estudiantes (US1) y paquetes de horas (US3)."""

from __future__ import annotations

import builtins
from datetime import date
from typing import Any

from app.core.audit import IAuditLogger
from app.core.exceptions import BusinessRuleViolation, Conflict, NotFound
from app.core.security.rbac import Permission, Principal, Role
from app.modules.clients_packages.interfaces import (
    IClientRepository,
    IDebtSettlementRepository,
    IGuardianRepository,
    IPackageRepository,
    IStudentRepository,
)
from app.modules.clients_packages.models import (
    Client,
    Guardian,
    HourPackage,
    PackageStatus,
    PackageType,
    PaymentStatus,
    SettlementMethod,
    Student,
)
from app.modules.clients_packages.schemas import (
    CashInSummary,
    ClientCreate,
    ClientDetail,
    ClientDTO,
    ConsumeResult,
    GuardianCreate,
    GuardianDTO,
    IncomeSummary,
    PackageCreate,
    PackageDTO,
    PackageQuote,
    PackageRef,
    PrepaidBalance,
    SettleDebtRequest,
    SettlementDTO,
    StudentCreate,
    StudentDTO,
)
from app.modules.notifications.schemas import NotificationType
from app.modules.notifications.services import NotificationService
from app.modules.settings.services import SettingsService
from app.modules.users.services import UserService
from app.shared.interfaces import IFileStorage
from app.shared.money import format_hours, hours_from_minutes, to_money
from app.shared.storage.upload_validator import UploadValidator


class ClientService:
    def __init__(self, clients: IClientRepository, guardians: IGuardianRepository,
                 audit: IAuditLogger) -> None:
        self._clients = clients
        self._guardians = guardians
        self._audit = audit

    def list(self, actor: Principal, q: str | None = None,
             active: bool | None = None) -> list[ClientDTO]:
        actor.require(Permission.VIEW_CLIENTS)
        return [ClientDTO.model_validate(c) for c in self._clients.list(q, active)]

    def get(self, actor: Principal, client_id: int) -> ClientDTO:
        actor.require(Permission.VIEW_CLIENTS)
        return ClientDTO.model_validate(self._get(client_id))

    def name_of(self, client_id: int) -> str:
        client = self._clients.get(client_id)
        return client.full_name if client else "—"

    def create(self, actor: Principal, data: ClientCreate) -> ClientDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        if data.document_number and self._clients.get_by_document(data.document_number):
            raise Conflict("Ya existe un cliente con ese documento.",
                           code="DUPLICATE_CLIENT_DOCUMENT")
        client = self._clients.add(Client(**data.model_dump(mode="json")))
        self._audit.record(actor_id=actor.id, action="CLIENT_CREATED", entity_type="client",
                           entity_id=client.id, after={"full_name": client.full_name})
        return ClientDTO.model_validate(client)

    def update(self, actor: Principal, client_id: int, data: ClientCreate) -> ClientDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        client = self._get(client_id)
        if data.document_number:
            other = self._clients.get_by_document(data.document_number)
            if other and other.id != client.id:
                raise Conflict("Ya existe un cliente con ese documento.",
                               code="DUPLICATE_CLIENT_DOCUMENT")
        for key, value in data.model_dump(mode="json").items():
            setattr(client, key, value)
        self._audit.record(actor_id=actor.id, action="CLIENT_UPDATED", entity_type="client",
                           entity_id=client.id)
        return ClientDTO.model_validate(client)

    def set_active(self, actor: Principal, client_id: int, active: bool) -> ClientDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        client = self._get(client_id)
        client.is_active = active
        return ClientDTO.model_validate(client)

    def add_guardian(self, actor: Principal, client_id: int,
                     data: GuardianCreate) -> GuardianDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        self._get(client_id)
        for g in self._guardians.list_for_client(client_id):
            if g.document_type == data.document_type and \
                    g.document_number == data.document_number:
                raise Conflict("Este acudiente ya está registrado para el cliente.",
                               code="DUPLICATE_GUARDIAN")
        guardian = self._guardians.add(Guardian(client_id=client_id,
                                                **data.model_dump(mode="json")))
        self._audit.record(actor_id=actor.id, action="GUARDIAN_CREATED",
                           entity_type="guardian", entity_id=guardian.id)
        return GuardianDTO.model_validate(guardian)

    def guardians(self, actor: Principal, client_id: int) -> builtins.list[GuardianDTO]:
        actor.require(Permission.VIEW_CLIENTS)
        return [GuardianDTO.model_validate(g) for g in self._guardians.list_for_client(client_id)]

    def _get(self, client_id: int) -> Client:
        client = self._clients.get(client_id)
        if client is None:
            raise NotFound("El cliente no existe.")
        return client


class StudentService:
    def __init__(self, students: IStudentRepository, clients: IClientRepository,
                 guardians: IGuardianRepository, storage: IFileStorage,
                 settings: SettingsService, audit: IAuditLogger, clock: Any) -> None:
        self._students = students
        self._clients = clients
        self._guardians = guardians
        self._storage = storage
        self._settings = settings
        self._audit = audit
        self._clock = clock
        self._validator = UploadValidator(allowed=("pdf", "jpg", "png"))

    def _today(self) -> date:
        today: date = self._clock.today()
        return today

    def create(self, actor: Principal, client_id: int, data: StudentCreate) -> StudentDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        if self._clients.get(client_id) is None:
            raise NotFound("El cliente no existe.")
        guardian = self._guardian(data.guardian_id)
        student = Student.create(client_id=client_id, full_name=data.full_name,
                                 birth_date=data.birth_date, consent_date=data.consent_date,
                                 guardian=guardian, today=self._today())
        self._students.add(student)
        self._audit.record(actor_id=actor.id, action="STUDENT_CREATED", entity_type="student",
                           entity_id=student.id,
                           after={"client_id": client_id, "consent_date": data.consent_date,
                                  "minor": student.is_minor_at_registration,
                                  "guardian_id": student.guardian_id})
        return StudentDTO.model_validate(student)

    def update(self, actor: Principal, student_id: int, data: StudentCreate) -> StudentDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        student = self._get(student_id)
        student.update(full_name=data.full_name, birth_date=data.birth_date,
                       consent_date=data.consent_date, guardian=self._guardian(data.guardian_id),
                       today=self._today())
        self._audit.record(actor_id=actor.id, action="STUDENT_UPDATED", entity_type="student",
                           entity_id=student.id)
        return StudentDTO.model_validate(student)

    def get(self, actor: Principal, student_id: int) -> StudentDTO:
        actor.require(Permission.VIEW_CLIENTS)
        return StudentDTO.model_validate(self._get(student_id))

    def list_for_client(self, actor: Principal, client_id: int) -> list[StudentDTO]:
        actor.require(Permission.VIEW_CLIENTS)
        return [StudentDTO.model_validate(s) for s in self._students.list_for_client(client_id)]

    def names(self, student_ids: list[int]) -> dict[int, str]:
        """Nombres de estudiantes (dato mínimo visible para tutores)."""
        return {s.id: s.full_name for s in self._students.get_many(student_ids)}

    def attach_consent_support(self, actor: Principal, student_id: int, content: bytes,
                               filename: str | None) -> StudentDTO:
        actor.require(Permission.MANAGE_CLIENTS)
        student = self._get(student_id)
        max_mb = self._settings.snapshot().max_upload_mb
        file = self._validator.validate(content, filename, max_mb)
        old = student.consent_support_path
        student.consent_support_path = self._storage.save(file.content, "consents",
                                                          file.extension)
        if old:
            self._storage.delete(old)
        self._audit.record(actor_id=actor.id, action="CONSENT_SUPPORT_UPLOADED",
                           entity_type="student", entity_id=student.id)
        return StudentDTO.model_validate(student)

    def consent_support(self, actor: Principal, student_id: int) -> tuple[bytes, str]:
        actor.require(Permission.DOWNLOAD_CONSENT_SUPPORT)
        student = self._get(student_id)
        if not student.consent_support_path:
            raise NotFound("El estudiante no tiene soporte de autorización cargado.")
        ext = student.consent_support_path.rsplit(".", 1)[-1]
        return self._storage.open(student.consent_support_path), ext

    def detail(self, actor: Principal, client: ClientDTO,
               guardians: list[GuardianDTO]) -> ClientDetail:
        return ClientDetail(client=client, guardians=guardians,
                            students=self.list_for_client(actor, client.id))

    def _guardian(self, guardian_id: int | None) -> Guardian | None:
        if guardian_id is None:
            return None
        guardian = self._guardians.get(guardian_id)
        if guardian is None:
            raise NotFound("El acudiente no existe.")
        return guardian

    def _get(self, student_id: int) -> Student:
        student = self._students.get(student_id)
        if student is None:
            raise NotFound("El estudiante no existe.")
        return student


class PackageService:
    """Paquetes de horas (US3). Única puerta de otros módulos hacia saldos y alertas."""

    def __init__(self, packages: IPackageRepository, settlements: IDebtSettlementRepository,
                 clients: IClientRepository, students: IStudentRepository,
                 settings: SettingsService, users: UserService,
                 notifications: NotificationService, audit: IAuditLogger, clock: Any) -> None:
        self._packages = packages
        self._settlements = settlements
        self._clients = clients
        self._students = students
        self._settings = settings
        self._users = users
        self._notifications = notifications
        self._audit = audit
        self._clock = clock

    # ---------------- administración (OWNER) ----------------
    def quote(self, package_type: PackageType, purchased_minutes: int) -> PackageQuote:
        rate = self._settings.snapshot().client_rate(package_type is PackageType.GROUP)
        return PackageQuote(package_type=package_type, purchased_minutes=purchased_minutes,
                            rate_per_hour=rate,
                            total_value=to_money(hours_from_minutes(purchased_minutes) * rate))

    def create(self, actor: Principal, data: PackageCreate) -> PackageDTO:
        actor.require(Permission.MANAGE_PACKAGES)
        client = self._clients.get(data.client_id)
        if client is None:
            raise NotFound("El cliente no existe.")
        if not client.is_active:
            raise BusinessRuleViolation("El cliente está inactivo.", code="CLIENT_INACTIVE")
        students = self._students.get_many(data.student_ids)
        if len(students) != len(set(data.student_ids)) or any(
                s.client_id != client.id or not s.is_active for s in students):
            raise BusinessRuleViolation("Los estudiantes deben ser activos y del mismo cliente.",
                                        code="INVALID_PACKAGE_STUDENTS",
                                        fields={"student_ids": "Selección inválida."})
        self._users.ensure_active_tutors(data.tutor_ids)
        snapshot = self._settings.snapshot()
        package = HourPackage.create(
            client_id=client.id, package_type=data.package_type,
            purchased_minutes=data.purchased_minutes,
            rate_per_hour=snapshot.client_rate(data.package_type is PackageType.GROUP),
            student_ids=data.student_ids, tutor_ids=data.tutor_ids, created_by=actor.id)
        self._packages.add(package)
        self._audit.record(actor_id=actor.id, action="PACKAGE_CREATED", entity_type="package",
                           entity_id=package.id,
                           after={"type": package.package_type.value,
                                  "minutes": package.purchased_minutes,
                                  "rate": package.applied_rate_per_hour,
                                  "total": package.total_value})
        return PackageDTO.model_validate(package)

    def get(self, actor: Principal, package_id: int) -> PackageDTO:
        actor.require(Permission.VIEW_PACKAGES)
        return PackageDTO.model_validate(self._get(package_id))

    def list(self, actor: Principal, client_id: int | None = None,
             status: PackageStatus | None = None, alert: bool | None = None) -> list[PackageDTO]:
        actor.require(Permission.VIEW_PACKAGES)
        return [PackageDTO.model_validate(p)
                for p in self._packages.list(client_id, status, alert)]

    def list_alerts(self, actor: Principal) -> builtins.list[PackageDTO]:
        actor.require(Permission.VIEW_PACKAGE_ALERTS)
        return [PackageDTO.model_validate(p) for p in self._packages.list_alerts()]

    def alerts_count(self) -> int:
        return len(self._packages.list_alerts())

    def reassign_tutors(self, actor: Principal, package_id: int,
                        tutor_ids: builtins.list[int]) -> PackageDTO:
        actor.require(Permission.MANAGE_PACKAGES)
        package = self._get(package_id)
        self._users.ensure_active_tutors(tutor_ids)
        before = package.tutor_ids
        package.reassign_tutors(tutor_ids)
        self._audit.record(actor_id=actor.id, action="PACKAGE_TUTORS_CHANGED",
                           entity_type="package", entity_id=package.id,
                           before={"tutor_ids": before}, after={"tutor_ids": package.tutor_ids})
        return PackageDTO.model_validate(package)

    def mark_paid(self, actor: Principal, package_id: int, paid_on: date) -> PackageDTO:
        actor.require(Permission.MANAGE_PACKAGES)
        package = self._get(package_id)
        package.mark_paid(paid_on, actor.id, self._clock.today())
        self._audit.record(actor_id=actor.id, action="PACKAGE_MARKED_PAID",
                           entity_type="package", entity_id=package.id,
                           after={"paid_on": paid_on})
        return PackageDTO.model_validate(package)

    def close(self, actor: Principal, package_id: int) -> PackageDTO:
        actor.require(Permission.MANAGE_PACKAGES)
        package = self._get(package_id)
        package.close()
        self._audit.record(actor_id=actor.id, action="PACKAGE_CLOSED", entity_type="package",
                           entity_id=package.id)
        return PackageDTO.model_validate(package)

    def settle_debt(self, actor: Principal, package_id: int,
                    data: SettleDebtRequest) -> SettlementDTO:
        actor.require(Permission.MANAGE_PACKAGES)
        package = self._for_update(package_id)
        target = None
        if data.method is SettlementMethod.DEDUCT_FROM_NEW and data.target_package_id:
            target = self._for_update(data.target_package_id)
        price = self._settings.snapshot().extra_hour_price
        minutes = data.minutes or package.debt_minutes
        settlement = package.settle_debt(method=data.method, minutes=minutes,
                                         decided_by=actor.id, now=self._clock.now_utc(),
                                         extra_hour_price=price, target=target)
        self._settlements.add(settlement)
        self._audit.record(actor_id=actor.id, action="PACKAGE_DEBT_SETTLED",
                           entity_type="package", entity_id=package.id,
                           after={"method": data.method.value, "minutes": minutes,
                                  "target_package_id": data.target_package_id,
                                  "amount": settlement.amount})
        if target is not None and target.debt_alert_active:
            self._notify_debt(target)
        return SettlementDTO.model_validate(settlement)

    def mark_settlement_paid(self, actor: Principal, settlement_id: int,
                             paid_on: date) -> SettlementDTO:
        actor.require(Permission.MANAGE_PACKAGES)
        settlement = self._settlements.get(settlement_id)
        if settlement is None:
            raise NotFound("El cargo extra no existe.")
        settlement.mark_paid(paid_on, self._clock.today())
        self._audit.record(actor_id=actor.id, action="EXTRA_CHARGE_MARKED_PAID",
                           entity_type="debt_settlement", entity_id=settlement.id,
                           after={"paid_on": paid_on})
        return SettlementDTO.model_validate(settlement)

    def settlements_for(self, actor: Principal, package_id: int) -> builtins.list[SettlementDTO]:
        actor.require(Permission.VIEW_PACKAGES)
        return [SettlementDTO.model_validate(s)
                for s in self._settlements.list_for_package(package_id)]

    def labels(self, package_ids: builtins.list[int]) -> dict[int, str]:
        result = {}
        for pid in dict.fromkeys(package_ids):
            package = self._packages.get(pid)
            if package is not None:
                result[pid] = self._label(package)
        return result

    # ---------------- API pública para otros módulos ----------------
    def options_for_tutor(self, tutor_id: int) -> builtins.list[PackageRef]:
        return [self._ref(p) for p in self._packages.list_for_tutor(tutor_id, active_only=True)]

    def get_for_tutor(self, package_id: int, tutor_id: int | None) -> PackageRef:
        """Valida que el paquete exista, esté activo y (si se indica) asignado al tutor."""
        package = self._packages.get(package_id)
        if package is None:
            raise NotFound("El paquete no existe.")
        if tutor_id is not None and not package.has_tutor(tutor_id):
            raise BusinessRuleViolation("El paquete no está asignado a este tutor.",
                                        code="PACKAGE_NOT_ASSIGNED",
                                        fields={"package_id": "No asignado."})
        return self._ref(package)

    def ref(self, package_id: int) -> PackageRef:
        return self.get_for_tutor(package_id, None)

    def consume(self, package_id: int, minutes: int) -> ConsumeResult:
        package = self._for_update(package_id)
        activated = package.consume(minutes)
        if activated:
            self._notify_debt(package)
        return ConsumeResult(package_id=package.id, balance_minutes=package.balance_minutes,
                             alert_activated=activated,
                             debt_alert_active=package.debt_alert_active)

    def restore(self, package_id: int, minutes: int) -> ConsumeResult:
        package = self._for_update(package_id)
        package.restore(minutes)
        return ConsumeResult(package_id=package.id, balance_minutes=package.balance_minutes,
                             alert_activated=False, debt_alert_active=package.debt_alert_active)

    def cash_in(self, since: date) -> CashInSummary:
        """Cobrado desde `since` (fecha de pago) y todo lo pendiente por cobrar a la fecha."""
        zero = to_money(0)
        packages = self._packages.list(None, None, None)
        extras = self._settlements.extra_charges_between(date(2000, 1, 1), self._clock.today())
        collected = sum((p.total_value for p in packages if p.payment_status is
                         PaymentStatus.PAID and p.paid_on and p.paid_on >= since), zero)
        collected += sum((s.amount or zero for s in extras if s.payment_status is
                          PaymentStatus.PAID and s.paid_on and s.paid_on >= since), zero)
        pending_pk = [p for p in packages if p.payment_status is not PaymentStatus.PAID]
        pending_ex = [s for s in extras if s.payment_status is not PaymentStatus.PAID]
        receivable = sum((p.total_value for p in pending_pk), zero) + sum(
            (s.amount or zero for s in pending_ex), zero)
        debt = [p for p in packages if p.is_active and p.balance_minutes < 0]
        return CashInSummary(collected=to_money(collected), receivable=to_money(receivable),
                             receivable_count=len(pending_pk) + len(pending_ex),
                             active_packages=sum(1 for p in packages if p.is_active),
                             debt_packages=len(debt),
                             debt_minutes=sum(p.debt_minutes for p in debt))

    def prepaid_balance(self) -> PrepaidBalance:
        """Saldo prepagado a la fecha, valorado a la tarifa con la que se vendió cada paquete."""
        active = [p for p in self._packages.list(None, PackageStatus.ACTIVE, None)
                  if p.balance_minutes > 0]
        value = sum((hours_from_minutes(p.balance_minutes) * p.applied_rate_per_hour
                     for p in active), to_money(0))
        return PrepaidBalance(minutes=sum(p.balance_minutes for p in active),
                              value=to_money(value), packages_count=len(active))

    def income_summary(self, start: date, end: date) -> IncomeSummary:
        """Ingresos del periodo por fecha de venta (FR-040)."""
        zero = to_money(0)
        paid = pending = extra_paid = extra_pending = zero
        packages = self._packages.created_between(start, end)
        for p in packages:
            if p.payment_status is PaymentStatus.PAID:
                paid += p.total_value
            else:
                pending += p.total_value
        for s in self._settlements.extra_charges_between(start, end):
            if s.payment_status is PaymentStatus.PAID:
                extra_paid += s.amount or zero
            else:
                extra_pending += s.amount or zero
        return IncomeSummary(packages_paid=paid, packages_pending=pending,
                             extra_paid=extra_paid, extra_pending=extra_pending,
                             packages_count=len(packages))

    # ---------------- internos ----------------
    def _notify_debt(self, package: HourPackage) -> None:
        client = self._clients.get(package.client_id)
        name = client.full_name if client else f"cliente {package.client_id}"
        if package.balance_minutes < 0:
            state = f"quedó en deuda de {format_hours(package.debt_minutes)}"
        else:
            state = "se quedó sin horas disponibles"
        self._notifications.notify_role(
            Role.OWNER, NotificationType.DEBT_ALERT, "Alerta de deuda / renovación",
            f"El paquete #{package.id} de {name} {state}. Las clases siguientes se "
            "registran igual y aumentan la deuda; revise la renovación.",
            link_path="/paquetes/alertas")

    def _label(self, package: HourPackage) -> str:
        names = [s.full_name for s in self._students.get_many(package.student_ids)]
        kind = "Grupal" if package.is_group else "Individual"
        return f"#{package.id} · {kind} · {', '.join(sorted(names)) or '—'}"

    def _ref(self, package: HourPackage) -> PackageRef:
        return PackageRef(id=package.id, client_id=package.client_id,
                          package_type=package.package_type, is_group=package.is_group,
                          is_active=package.is_active, balance_minutes=package.balance_minutes,
                          label=self._label(package))

    def _get(self, package_id: int) -> HourPackage:
        package = self._packages.get(package_id)
        if package is None:
            raise NotFound("El paquete no existe.")
        return package

    def _for_update(self, package_id: int) -> HourPackage:
        package = self._packages.get_for_update(package_id)
        if package is None:
            raise NotFound("El paquete no existe.")
        return package
