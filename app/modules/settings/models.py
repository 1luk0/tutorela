"""Parámetros de negocio versionados, append-only (data-model.md §3.2, Principio III)."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_ARGS, Base, DateTime6, IdType, TimestampMixin


class SettingKey(StrEnum):
    TUTOR_RATE_INDIVIDUAL = "TUTOR_RATE_INDIVIDUAL"
    TUTOR_RATE_GROUP = "TUTOR_RATE_GROUP"
    TRANSPORT_ALLOWANCE = "TRANSPORT_ALLOWANCE"
    MATERIALS_CAP_PER_HOUR = "MATERIALS_CAP_PER_HOUR"
    CLIENT_RATE_INDIVIDUAL = "CLIENT_RATE_INDIVIDUAL"
    CLIENT_RATE_GROUP = "CLIENT_RATE_GROUP"
    EXTRA_HOUR_PRICE = "EXTRA_HOUR_PRICE"
    CUT_DAYS = "CUT_DAYS"
    REGISTRATION_OFFSET_DAYS = "REGISTRATION_OFFSET_DAYS"
    APPROVAL_DEADLINE_OFFSET_DAYS = "APPROVAL_DEADLINE_OFFSET_DAYS"
    MAX_UPLOAD_MB = "MAX_UPLOAD_MB"
    OPENING_CASH = "OPENING_CASH"


@dataclass(frozen=True)
class SettingSpec:
    label: str
    kind: str  # money | int | int_list
    help: str
    min_value: int = 0
    max_value: int | None = None
    allow_zero: bool = False


SETTING_SPECS: dict[SettingKey, SettingSpec] = {
    SettingKey.TUTOR_RATE_INDIVIDUAL: SettingSpec(
        "Tarifa del tutor por hora (individual)", "money",
        "Valor que se paga al tutor por cada hora de clase individual."),
    SettingKey.TUTOR_RATE_GROUP: SettingSpec(
        "Tarifa del tutor por hora (grupal)", "money",
        "Valor que se paga al tutor por cada hora de clase grupal."),
    SettingKey.TRANSPORT_ALLOWANCE: SettingSpec(
        "Auxilio de transporte por clase presencial", "money",
        "Se suma una vez por cada clase presencial.", allow_zero=True),
    SettingKey.MATERIALS_CAP_PER_HOUR: SettingSpec(
        "Tope de materiales por hora", "money",
        "Máximo de gastos de materiales permitido por hora de clase.", allow_zero=True),
    SettingKey.CLIENT_RATE_INDIVIDUAL: SettingSpec(
        "Tarifa de cobro por hora (paquete individual)", "money",
        "Precio por hora que paga el cliente en paquetes individuales."),
    SettingKey.CLIENT_RATE_GROUP: SettingSpec(
        "Tarifa de cobro por hora (paquete grupal)", "money",
        "Precio por hora que paga el cliente en paquetes grupales."),
    SettingKey.EXTRA_HOUR_PRICE: SettingSpec(
        "Precio de hora extra individual (deudas)", "money",
        "Precio fijo para cobrar horas de deuda como clases extra."),
    SettingKey.CUT_DAYS: SettingSpec(
        "Días de corte", "int_list", "Días del mes en que se hace el corte, p. ej. 15, 30.",
        min_value=1, max_value=31),
    SettingKey.REGISTRATION_OFFSET_DAYS: SettingSpec(
        "Días antes del corte para registrar clases", "int",
        "1 = el tutor puede registrar hasta el día anterior al corte.", min_value=0,
        max_value=10, allow_zero=True),
    SettingKey.APPROVAL_DEADLINE_OFFSET_DAYS: SettingSpec(
        "Días después del corte para aprobar (fecha máxima)", "int",
        "0 = la aprobación cierra a las 23:59 del día de corte.", min_value=0, max_value=10,
        allow_zero=True),
    SettingKey.MAX_UPLOAD_MB: SettingSpec(
        "Tamaño máximo de PDF firmado (MB)", "int", "Límite de tamaño de archivos subidos.",
        min_value=1, max_value=20),
    SettingKey.OPENING_CASH: SettingSpec(
        "Saldo inicial de caja", "money",
        "Dinero en el banco al inicio del día en que se registra. Desde esa fecha Tutorela suma "
        "lo cobrado y resta lo pagado a tutores para estimar el dinero disponible. Actualícelo "
        "cuando concilie con el extracto bancario.", allow_zero=True),
}


class SystemSetting(TimestampMixin, Base):
    __tablename__ = "system_settings"
    __table_args__ = (UniqueConstraint("setting_key", "valid_from",
                                       name="uq_setting_key_valid_from"), MYSQL_TABLE_ARGS)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    setting_key: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[Any] = mapped_column(JSON, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime6, nullable=False)
    # NULL = valor inicial sembrado por la migración (antes de existir usuarios).
    changed_by: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                      ondelete="RESTRICT"),
                                                   nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    @property
    def key(self) -> SettingKey:
        return SettingKey(self.setting_key)
