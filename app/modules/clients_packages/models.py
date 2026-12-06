"""Clientes, acudientes, estudiantes y paquetes de horas (data-model.md §3.3–§3.8)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import (
    MYSQL_TABLE_ARGS,
    Base,
    DateTime6,
    IdType,
    TimestampMixin,
    UIntType,
)
from app.core.exceptions import BusinessRuleViolation, InvalidStateTransition
from app.shared.money import hours_from_minutes, to_money

ADULT_AGE = 18


def _enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


def age_on(birth_date: date, on: date) -> int:
    years = on.year - birth_date.year
    if (on.month, on.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


class DocumentType(StrEnum):
    CC = "CC"
    CE = "CE"
    PA = "PA"
    TI = "TI"
    PPT = "PPT"


class Client(TimestampMixin, Base):
    __tablename__ = "clients"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    document_number: Mapped[str | None] = mapped_column(String(20), nullable=True, unique=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("is_active", True)
        super().__init__(**kwargs)


class Guardian(TimestampMixin, Base):
    """Acudiente / representante legal que otorga el consentimiento (Ley 1581/1098)."""

    __tablename__ = "guardians"
    __table_args__ = (UniqueConstraint("client_id", "document_type", "document_number",
                                       name="uq_guardians_client_document"), MYSQL_TABLE_ARGS)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(IdType, ForeignKey("clients.id", ondelete="RESTRICT"),
                                           nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    document_type: Mapped[DocumentType] = mapped_column(_enum(DocumentType, "document_type"),
                                                        nullable=False)
    document_number: Mapped[str] = mapped_column(String(20), nullable=False)
    relationship: Mapped[str] = mapped_column(String(50), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)


class Student(TimestampMixin, Base):
    __tablename__ = "students"
    __table_args__ = (
        CheckConstraint("is_minor_at_registration = 0 OR guardian_id IS NOT NULL",
                        name="minor_requires_guardian"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(IdType, ForeignKey("clients.id", ondelete="RESTRICT"),
                                           nullable=False)
    guardian_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("guardians.id",
                                                                       ondelete="RESTRICT"),
                                                    nullable=True)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_minor_at_registration: Mapped[bool] = mapped_column(Boolean, nullable=False)
    consent_date: Mapped[date] = mapped_column(Date, nullable=False)
    consent_support_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    @classmethod
    def create(cls, *, client_id: int, full_name: str, birth_date: date,
               consent_date: date | None, guardian: Guardian | None, today: date) -> Student:
        """Fábrica que aplica las reglas de la Ley 1581/1098 (FR-004)."""
        cls._validate(client_id, birth_date, consent_date, guardian, today)
        assert consent_date is not None
        return cls(client_id=client_id, full_name=" ".join(full_name.split()),
                   birth_date=birth_date, consent_date=consent_date,
                   guardian_id=guardian.id if guardian else None,
                   is_minor_at_registration=age_on(birth_date, today) < ADULT_AGE,
                   is_active=True)

    def update(self, *, full_name: str, birth_date: date, consent_date: date | None,
               guardian: Guardian | None, today: date) -> None:
        self._validate(self.client_id, birth_date, consent_date, guardian, today,
                       registration_date=self.created_at.date() if self.created_at else today)
        assert consent_date is not None
        self.full_name = " ".join(full_name.split())
        self.birth_date = birth_date
        self.consent_date = consent_date
        self.guardian_id = guardian.id if guardian else None
        reg = self.created_at.date() if self.created_at else today
        self.is_minor_at_registration = age_on(birth_date, reg) < ADULT_AGE

    @staticmethod
    def _validate(client_id: int, birth_date: date, consent_date: date | None,
                  guardian: Guardian | None, today: date,
                  registration_date: date | None = None) -> None:
        if birth_date >= today:
            raise BusinessRuleViolation("La fecha de nacimiento debe ser anterior a hoy.",
                                        code="INVALID_BIRTH_DATE",
                                        fields={"birth_date": "Fecha inválida."})
        if consent_date is None:
            raise BusinessRuleViolation(
                "La fecha de autorización de tratamiento de datos es obligatoria (Ley 1581 de "
                "2012).", code="CONSENT_DATE_REQUIRED",
                fields={"consent_date": "Campo obligatorio."})
        if consent_date > today:
            raise BusinessRuleViolation("La fecha de autorización no puede ser futura.",
                                        code="INVALID_CONSENT_DATE",
                                        fields={"consent_date": "No puede ser futura."})
        is_minor = age_on(birth_date, registration_date or today) < ADULT_AGE
        if is_minor and guardian is None:
            raise BusinessRuleViolation(
                "Los estudiantes menores de edad requieren los datos del acudiente que otorga "
                "el consentimiento (Ley 1098 de 2006).", code="MINOR_REQUIRES_GUARDIAN",
                fields={"guardian_id": "Selecciona o registra el acudiente."})
        if guardian is not None and guardian.client_id != client_id:
            raise BusinessRuleViolation("El acudiente debe pertenecer al mismo cliente.",
                                        code="GUARDIAN_CLIENT_MISMATCH")

    @property
    def is_minor_today(self) -> bool:
        return age_on(self.birth_date, date.today()) < ADULT_AGE


# ======================= Paquetes de horas (US3) =======================
Money = Numeric(12, 2)


class PackageType(StrEnum):
    INDIVIDUAL = "INDIVIDUAL"
    GROUP = "GROUP"

    @property
    def label(self) -> str:
        return "Individual" if self is PackageType.INDIVIDUAL else "Grupal"


class PaymentStatus(StrEnum):
    PENDING = "PENDING"
    PAID = "PAID"


class PackageStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CLOSED = "CLOSED"


class SettlementMethod(StrEnum):
    EXTRA_CHARGE = "EXTRA_CHARGE"
    DEDUCT_FROM_NEW = "DEDUCT_FROM_NEW"


class PackageStudent(Base):
    __tablename__ = "package_students"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    package_id: Mapped[int] = mapped_column(IdType, ForeignKey("hour_packages.id",
                                                               ondelete="CASCADE"),
                                            primary_key=True)
    student_id: Mapped[int] = mapped_column(IdType, ForeignKey("students.id",
                                                               ondelete="RESTRICT"),
                                            primary_key=True)


class PackageTutor(Base):
    __tablename__ = "package_tutors"
    __table_args__ = (MYSQL_TABLE_ARGS,)

    package_id: Mapped[int] = mapped_column(IdType, ForeignKey("hour_packages.id",
                                                               ondelete="CASCADE"),
                                            primary_key=True)
    tutor_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                          primary_key=True)


def _check_minutes(minutes: int, field: str = "minutes") -> None:
    if minutes <= 0 or minutes % 15 != 0:
        raise BusinessRuleViolation("Las horas deben ser positivas y en múltiplos de 15 minutos.",
                                    code="INVALID_MINUTES", fields={field: "Valor inválido."})


class HourPackage(TimestampMixin, Base):
    """Paquete prepagado de horas con control de saldo y alerta de deuda (FR-011..FR-015)."""

    __tablename__ = "hour_packages"
    __table_args__ = (
        CheckConstraint("purchased_minutes > 0 AND MOD(purchased_minutes, 15) = 0",
                        name="purchased_minutes"),
        CheckConstraint("(payment_status = 'PAID') = (paid_on IS NOT NULL)", name="paid_on"),
        Index("ix_pkg_client_status", "client_id", "status"),
        Index("ix_pkg_alert", "debt_alert_active"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(IdType, ForeignKey("clients.id", ondelete="RESTRICT"),
                                           nullable=False)
    package_type: Mapped[PackageType] = mapped_column(_enum(PackageType, "package_type"),
                                                      nullable=False)
    purchased_minutes: Mapped[int] = mapped_column(UIntType, nullable=False)
    balance_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    applied_rate_per_hour: Mapped[Decimal] = mapped_column(Money, nullable=False)
    total_value: Mapped[Decimal] = mapped_column(Money, nullable=False)
    payment_status: Mapped[PaymentStatus] = mapped_column(
        _enum(PaymentStatus, "payment_status"), nullable=False, default=PaymentStatus.PENDING)
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    paid_marked_by: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                          ondelete="RESTRICT"),
                                                       nullable=True)
    debt_alert_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[PackageStatus] = mapped_column(_enum(PackageStatus, "package_status"),
                                                  nullable=False, default=PackageStatus.ACTIVE)
    created_by: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                            nullable=False)
    version: Mapped[int] = mapped_column(UIntType, nullable=False)

    student_links: Mapped[list[PackageStudent]] = relationship(
        cascade="all, delete-orphan", lazy="selectin")
    tutor_links: Mapped[list[PackageTutor]] = relationship(
        cascade="all, delete-orphan", lazy="selectin")

    __mapper_args__ = {"version_id_col": version}

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("payment_status", PaymentStatus.PENDING)
        kwargs.setdefault("status", PackageStatus.ACTIVE)
        kwargs.setdefault("debt_alert_active", False)
        kwargs.setdefault("version", 1)
        super().__init__(**kwargs)

    # ---------- fábrica ----------
    @classmethod
    def create(cls, *, client_id: int, package_type: PackageType, purchased_minutes: int,
               rate_per_hour: Decimal, student_ids: list[int], tutor_ids: list[int],
               created_by: int) -> HourPackage:
        _check_minutes(purchased_minutes, "purchased_minutes")
        cls._validate_members(package_type, student_ids, tutor_ids)
        rate = to_money(rate_per_hour)
        return cls(client_id=client_id, package_type=package_type,
                   purchased_minutes=purchased_minutes, balance_minutes=purchased_minutes,
                   applied_rate_per_hour=rate,
                   total_value=to_money(hours_from_minutes(purchased_minutes) * rate),
                   created_by=created_by,
                   student_links=[PackageStudent(student_id=s)
                                  for s in dict.fromkeys(student_ids)],
                   tutor_links=[PackageTutor(tutor_id=t) for t in dict.fromkeys(tutor_ids)])

    @staticmethod
    def _validate_members(package_type: PackageType, student_ids: list[int],
                          tutor_ids: list[int]) -> None:
        students = set(student_ids)
        if package_type is PackageType.INDIVIDUAL and len(students) != 1:
            raise BusinessRuleViolation("Un paquete individual debe tener exactamente un "
                                        "estudiante.", code="INVALID_PACKAGE_STUDENTS",
                                        fields={"student_ids": "Selecciona un estudiante."})
        if package_type is PackageType.GROUP and len(students) < 2:
            raise BusinessRuleViolation("Un paquete grupal debe tener al menos dos estudiantes.",
                                        code="INVALID_PACKAGE_STUDENTS",
                                        fields={"student_ids": "Selecciona dos o más."})
        if not tutor_ids:
            raise BusinessRuleViolation("Asigna al menos un tutor al paquete.",
                                        code="PACKAGE_REQUIRES_TUTOR",
                                        fields={"tutor_ids": "Selecciona un tutor."})

    # ---------- consultas ----------
    @property
    def student_ids(self) -> list[int]:
        return [link.student_id for link in self.student_links]

    @property
    def tutor_ids(self) -> list[int]:
        return [link.tutor_id for link in self.tutor_links]

    @property
    def is_group(self) -> bool:
        return self.package_type is PackageType.GROUP

    @property
    def is_active(self) -> bool:
        return self.status is PackageStatus.ACTIVE

    @property
    def debt_minutes(self) -> int:
        return max(0, -self.balance_minutes)

    def has_tutor(self, tutor_id: int) -> bool:
        return tutor_id in self.tutor_ids

    # ---------- comportamiento ----------
    def consume(self, minutes: int) -> bool:
        """Descuenta saldo sin bloquear (FR-014). Devuelve True si la alerta se activó ahora."""
        if not self.is_active:
            raise BusinessRuleViolation("El paquete está cerrado.", code="PACKAGE_CLOSED")
        if minutes <= 0:
            raise BusinessRuleViolation("Minutos inválidos.", code="INVALID_MINUTES")
        was_active = self.debt_alert_active
        self.balance_minutes -= minutes
        if self.balance_minutes <= 0:
            self.debt_alert_active = True
        return self.debt_alert_active and not was_active

    def restore(self, minutes: int) -> None:
        if minutes <= 0:
            raise BusinessRuleViolation("Minutos inválidos.", code="INVALID_MINUTES")
        self.balance_minutes += minutes
        if self.balance_minutes > 0:
            self.debt_alert_active = False

    def settle_debt(self, *, method: SettlementMethod, minutes: int, decided_by: int,
                    now: datetime, extra_hour_price: Decimal | None = None,
                    target: HourPackage | None = None) -> DebtSettlement:
        """Salda la deuda (FR-015): cargo extra o descuento del paquete nuevo."""
        if self.balance_minutes >= 0:
            raise BusinessRuleViolation("El paquete no tiene horas en deuda.", code="NO_DEBT")
        if minutes != self.debt_minutes:
            raise BusinessRuleViolation(
                f"Los minutos a saldar deben ser iguales a la deuda ({self.debt_minutes} min).",
                code="SETTLEMENT_MINUTES_MISMATCH", fields={"minutes": "No coincide."})
        if method is SettlementMethod.EXTRA_CHARGE:
            if extra_hour_price is None:
                raise BusinessRuleViolation("Falta el precio de la hora extra.",
                                            code="EXTRA_PRICE_REQUIRED")
            price = to_money(extra_hour_price)
            settlement = DebtSettlement(
                package_id=self.id, method=method, minutes=minutes, target_package_id=None,
                unit_price_per_hour=price, amount=to_money(hours_from_minutes(minutes) * price),
                payment_status=PaymentStatus.PENDING, decided_by=decided_by, decided_at=now)
            self.balance_minutes = 0
            self.debt_alert_active = False
            return settlement
        if target is None:
            raise BusinessRuleViolation("Selecciona el paquete nuevo del que se descontará.",
                                        code="TARGET_PACKAGE_REQUIRED",
                                        fields={"target_package_id": "Obligatorio."})
        if target.id == self.id or target.client_id != self.client_id or not target.is_active:
            raise BusinessRuleViolation("El paquete destino debe ser otro paquete activo del "
                                        "mismo cliente.", code="INVALID_TARGET_PACKAGE")
        target.consume(minutes)
        self.balance_minutes = 0
        self.debt_alert_active = False
        self.status = PackageStatus.CLOSED
        return DebtSettlement(package_id=self.id, method=method, minutes=minutes,
                              target_package_id=target.id, decided_by=decided_by,
                              decided_at=now)

    def mark_paid(self, paid_on: date, by: int, today: date) -> None:
        if self.payment_status is PaymentStatus.PAID:
            raise InvalidStateTransition("El paquete ya está marcado como pagado.")
        if paid_on > today:
            raise BusinessRuleViolation("La fecha de pago no puede ser futura.",
                                        code="INVALID_PAID_ON")
        self.payment_status = PaymentStatus.PAID
        self.paid_on = paid_on
        self.paid_marked_by = by

    def close(self) -> None:
        if not self.is_active:
            raise InvalidStateTransition("El paquete ya está cerrado.")
        self.status = PackageStatus.CLOSED
        if self.balance_minutes >= 0:
            self.debt_alert_active = False

    def reassign_tutors(self, tutor_ids: list[int]) -> None:
        if not tutor_ids:
            raise BusinessRuleViolation("Asigna al menos un tutor al paquete.",
                                        code="PACKAGE_REQUIRES_TUTOR")
        wanted = list(dict.fromkeys(tutor_ids))
        kept = [link for link in self.tutor_links if link.tutor_id in wanted]
        current = {link.tutor_id for link in kept}
        self.tutor_links = kept + [PackageTutor(tutor_id=t) for t in wanted if t not in current]


class DebtSettlement(Base):
    __tablename__ = "package_debt_settlements"
    __table_args__ = (
        CheckConstraint("minutes > 0", name="minutes_positive"),
        CheckConstraint(
            "(method = 'EXTRA_CHARGE' AND target_package_id IS NULL AND unit_price_per_hour IS "
            "NOT NULL AND amount IS NOT NULL AND payment_status IS NOT NULL) OR "
            "(method = 'DEDUCT_FROM_NEW' AND target_package_id IS NOT NULL AND "
            "unit_price_per_hour IS NULL AND amount IS NULL)", name="method_fields"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    package_id: Mapped[int] = mapped_column(IdType, ForeignKey("hour_packages.id",
                                                               ondelete="RESTRICT"),
                                            nullable=False, index=True)
    method: Mapped[SettlementMethod] = mapped_column(_enum(SettlementMethod,
                                                           "settlement_method"), nullable=False)
    minutes: Mapped[int] = mapped_column(UIntType, nullable=False)
    target_package_id: Mapped[int | None] = mapped_column(IdType, ForeignKey(
        "hour_packages.id", ondelete="RESTRICT"), nullable=True)
    unit_price_per_hour: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    payment_status: Mapped[PaymentStatus | None] = mapped_column(
        _enum(PaymentStatus, "payment_status"), nullable=True)
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    decided_by: Mapped[int] = mapped_column(IdType, ForeignKey("users.id", ondelete="RESTRICT"),
                                            nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime6, nullable=False)

    def mark_paid(self, paid_on: date, today: date) -> None:
        if self.method is not SettlementMethod.EXTRA_CHARGE:
            raise InvalidStateTransition("Solo los cargos extra se marcan como pagados.")
        if self.payment_status is PaymentStatus.PAID:
            raise InvalidStateTransition("El cargo extra ya está pagado.")
        if paid_on > today:
            raise BusinessRuleViolation("La fecha de pago no puede ser futura.",
                                        code="INVALID_PAID_ON")
        self.payment_status = PaymentStatus.PAID
        self.paid_on = paid_on
