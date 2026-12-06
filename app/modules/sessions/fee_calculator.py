"""Cálculo de honorarios de una clase (FR-018, FR-019; data-model.md §5)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from app.core.exceptions import BusinessRuleViolation
from app.modules.settings.schemas import SettingsSnapshot
from app.shared.money import ZERO, format_cop, hours_from_minutes, to_money


class Modality(StrEnum):
    IN_PERSON = "IN_PERSON"
    VIRTUAL = "VIRTUAL"

    @property
    def label(self) -> str:
        return "Presencial" if self is Modality.IN_PERSON else "Virtual"


MIN_DURATION = 15
MAX_DURATION = 480


def validate_duration(minutes: int) -> None:
    if minutes < MIN_DURATION or minutes > MAX_DURATION or minutes % 15 != 0:
        raise BusinessRuleViolation(
            "La duración debe estar entre 15 minutos y 8 horas, en fracciones de 15 minutos.",
            code="INVALID_DURATION", fields={"duration_minutes": "Duración inválida."})


@dataclass(frozen=True)
class FeeBreakdown:
    hourly_rate: Decimal
    transport: Decimal
    materials_cap_per_hour: Decimal
    max_materials: Decimal
    materials_amount: Decimal
    fee_amount: Decimal
    total_amount: Decimal


class FeeCalculator:
    """Servicio de dominio puro: sin estado ni dependencias de infraestructura."""

    def calculate(self, *, is_group: bool, duration_minutes: int, modality: Modality,
                  materials_amount: Decimal | int | str, snapshot: SettingsSnapshot,
                  enforce_cap: bool = True) -> FeeBreakdown:
        validate_duration(duration_minutes)
        materials = to_money(materials_amount or 0)
        if materials < ZERO:
            raise BusinessRuleViolation("Los materiales no pueden ser negativos.",
                                        code="INVALID_MATERIALS",
                                        fields={"materials_amount": "Valor inválido."})
        hours = hours_from_minutes(duration_minutes)
        rate = to_money(snapshot.tutor_rate(is_group))
        cap_per_hour = to_money(snapshot.materials_cap_per_hour)
        max_materials = to_money(cap_per_hour * hours)
        if enforce_cap and materials > max_materials:
            raise BusinessRuleViolation(
                f"Los materiales superan el máximo permitido para esta clase: "
                f"{format_cop(max_materials)}.", code="MATERIALS_CAP_EXCEEDED",
                fields={"materials_amount": f"Máximo {format_cop(max_materials)}."})
        transport = to_money(snapshot.transport_allowance) if modality is Modality.IN_PERSON \
            else to_money(0)
        fee = to_money(rate * hours)
        return FeeBreakdown(hourly_rate=rate, transport=transport,
                            materials_cap_per_hour=cap_per_hour, max_materials=max_materials,
                            materials_amount=materials, fee_amount=fee,
                            total_amount=to_money(fee + transport + materials))
