"""Parámetros de negocio con historial y consulta por fecha (FR-009, FR-010)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from app.core.audit import IAuditLogger
from app.core.exceptions import BusinessRuleViolation, NotFound
from app.core.security.rbac import Permission, Principal
from app.modules.settings.interfaces import ISettingRepository
from app.modules.settings.models import SETTING_SPECS, SettingKey, SystemSetting
from app.modules.settings.schemas import SettingsSnapshot, SettingVersion, SettingView
from app.shared.money import format_cop, parse_money, to_money

# Tolerancia para considerar "ahora" un valid_from enviado por el cliente.
_RETRO_TOLERANCE = timedelta(minutes=5)


class SettingsService:
    def __init__(self, settings: ISettingRepository, audit: IAuditLogger,
                 now: Callable[[], datetime]) -> None:
        self._repo = settings
        self._audit = audit
        self._now = now

    # ---- lectura (cualquier módulo) ----
    def get(self, key: SettingKey, at: datetime | None = None) -> Any:
        row = self._repo.current(key.value, at or self._now())
        if row is None:
            raise NotFound(f"El parámetro {SETTING_SPECS[key].label} no está configurado.")
        return self._decode(key, row.value)

    def get_with_date(self, key: SettingKey) -> tuple[Any, datetime] | None:
        """Valor vigente y desde cuándo rige (None si nunca se configuró)."""
        row = self._repo.current(key.value, self._now())
        return None if row is None else (self._decode(key, row.value), row.valid_from)

    def opening_cash(self) -> tuple[Any, datetime] | None:
        """Saldo inicial de caja vigente y desde cuándo rige (para el estado de la empresa)."""
        return self.get_with_date(SettingKey.OPENING_CASH)

    def snapshot(self, at: datetime | None = None) -> SettingsSnapshot:
        at = at or self._now()
        g = self.get
        return SettingsSnapshot(
            at=at,
            tutor_rate_individual=g(SettingKey.TUTOR_RATE_INDIVIDUAL, at),
            tutor_rate_group=g(SettingKey.TUTOR_RATE_GROUP, at),
            transport_allowance=g(SettingKey.TRANSPORT_ALLOWANCE, at),
            materials_cap_per_hour=g(SettingKey.MATERIALS_CAP_PER_HOUR, at),
            client_rate_individual=g(SettingKey.CLIENT_RATE_INDIVIDUAL, at),
            client_rate_group=g(SettingKey.CLIENT_RATE_GROUP, at),
            extra_hour_price=g(SettingKey.EXTRA_HOUR_PRICE, at),
            cut_days=g(SettingKey.CUT_DAYS, at),
            registration_offset_days=g(SettingKey.REGISTRATION_OFFSET_DAYS, at),
            approval_deadline_offset_days=g(SettingKey.APPROVAL_DEADLINE_OFFSET_DAYS, at),
            max_upload_mb=g(SettingKey.MAX_UPLOAD_MB, at),
        )

    def list_current(self, actor: Principal) -> list[SettingView]:
        actor.require(Permission.VIEW_SETTINGS)
        now = self._now()
        views = []
        for key, spec in SETTING_SPECS.items():
            row = self._repo.current(key.value, now)
            if row is None:
                continue
            value = self._decode(key, row.value)
            views.append(SettingView(key=key.value, label=spec.label, kind=spec.kind,
                                     help=spec.help, value=row.value,
                                     display_value=self.display(key, value),
                                     valid_from=row.valid_from, changed_by=row.changed_by))
        return views

    def history(self, actor: Principal, key: SettingKey) -> list[SettingVersion]:
        actor.require(Permission.VIEW_SETTINGS_HISTORY)
        return [SettingVersion(value=r.value, valid_from=r.valid_from, changed_by=r.changed_by,
                               reason=r.reason) for r in self._repo.history(key.value)]

    # ---- escritura (solo Dueña) ----
    def change(self, actor: Principal, key: SettingKey, raw_value: str,
               valid_from: datetime | None = None, reason: str | None = None) -> SettingView:
        actor.require(Permission.MANAGE_SETTINGS)
        now = self._now()
        effective = valid_from or now
        if effective < now - _RETRO_TOLERANCE:
            raise BusinessRuleViolation(
                "No se puede cambiar un parámetro con fecha pasada; los cortes cerrados deben "
                "conservar sus valores.", code="RETROACTIVE_SETTING")
        stored = self._encode(key, raw_value)
        previous = self._repo.current(key.value, now)
        row = self._repo.append(SystemSetting(setting_key=key.value, value=stored,
                                              valid_from=effective, changed_by=actor.id,
                                              reason=(reason or None)))
        self._audit.record(actor_id=actor.id, action="SETTING_CHANGED", entity_type="setting",
                           entity_id=row.id or 0,
                           before={"key": key.value,
                                   "value": previous.value if previous else None},
                           after={"key": key.value, "value": stored,
                                  "valid_from": effective}, reason=reason)
        spec = SETTING_SPECS[key]
        return SettingView(key=key.value, label=spec.label, kind=spec.kind, help=spec.help,
                           value=stored, display_value=self.display(key,
                                                                    self._decode(key, stored)),
                           valid_from=effective, changed_by=actor.id)

    # ---- codificación ----
    @staticmethod
    def display(key: SettingKey, value: Any) -> str:
        kind = SETTING_SPECS[key].kind
        if kind == "money":
            return format_cop(value)
        if kind == "int_list":
            return ", ".join(str(v) for v in value)
        return str(value)

    @staticmethod
    def _decode(key: SettingKey, stored: Any) -> Any:
        kind = SETTING_SPECS[key].kind
        if kind == "money":
            return to_money(stored)
        if kind == "int_list":
            return sorted(int(v) for v in stored)
        return int(stored)

    decode = _decode

    @staticmethod
    def _encode(key: SettingKey, raw: str) -> Any:
        spec = SETTING_SPECS[key]
        text = str(raw).strip()
        if spec.kind == "money":
            try:
                amount = parse_money(text)
            except ValueError:
                raise BusinessRuleViolation(f"{spec.label}: ingresa un valor numérico.",
                                            code="INVALID_SETTING_VALUE")
            if amount < 0 or (amount == 0 and not spec.allow_zero):
                raise BusinessRuleViolation(f"{spec.label}: el valor debe ser mayor que cero.",
                                            code="INVALID_SETTING_VALUE")
            if amount > Decimal("99999999.99"):
                raise BusinessRuleViolation(f"{spec.label}: valor demasiado alto.",
                                            code="INVALID_SETTING_VALUE")
            return str(amount)
        if spec.kind == "int_list":
            try:
                days = sorted({int(p) for p in text.replace(";", ",").split(",") if p.strip()})
            except ValueError:
                raise BusinessRuleViolation(f"{spec.label}: usa números separados por comas.",
                                            code="INVALID_SETTING_VALUE")
            if not days or any(d < spec.min_value or d > (spec.max_value or 31) for d in days):
                raise BusinessRuleViolation(f"{spec.label}: cada día debe estar entre 1 y 31.",
                                            code="INVALID_SETTING_VALUE")
            return days
        try:
            number = int(text)
        except ValueError:
            raise BusinessRuleViolation(f"{spec.label}: ingresa un número entero.",
                                        code="INVALID_SETTING_VALUE")
        if number < spec.min_value or (spec.max_value is not None and number > spec.max_value):
            raise BusinessRuleViolation(
                f"{spec.label}: el valor debe estar entre {spec.min_value} y {spec.max_value}.",
                code="INVALID_SETTING_VALUE")
        return number
