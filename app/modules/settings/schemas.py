"""DTOs de parámetros (públicos para otros módulos)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


@dataclass(frozen=True)
class SettingsSnapshot:
    """Valores vigentes en un instante; los demás módulos guardan copias de estos valores."""

    at: datetime
    tutor_rate_individual: Decimal
    tutor_rate_group: Decimal
    transport_allowance: Decimal
    materials_cap_per_hour: Decimal
    client_rate_individual: Decimal
    client_rate_group: Decimal
    extra_hour_price: Decimal
    cut_days: list[int]
    registration_offset_days: int
    approval_deadline_offset_days: int
    max_upload_mb: int

    def tutor_rate(self, is_group: bool) -> Decimal:
        return self.tutor_rate_group if is_group else self.tutor_rate_individual

    def client_rate(self, is_group: bool) -> Decimal:
        return self.client_rate_group if is_group else self.client_rate_individual


class SettingView(BaseModel):
    key: str
    label: str
    kind: str
    help: str
    value: Any
    display_value: str
    valid_from: datetime
    changed_by: int | None


class SettingVersion(BaseModel):
    value: Any
    valid_from: datetime
    changed_by: int | None
    reason: str | None


class SettingChange(BaseModel):
    value: str = Field(min_length=1, max_length=100)
    valid_from: datetime | None = None
    reason: str | None = Field(default=None, max_length=255)
