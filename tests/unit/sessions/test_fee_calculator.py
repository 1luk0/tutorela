from datetime import datetime
from decimal import Decimal

import pytest

from app.core.exceptions import BusinessRuleViolation
from app.modules.sessions.fee_calculator import FeeCalculator, Modality
from app.modules.settings.schemas import SettingsSnapshot

SNAP = SettingsSnapshot(
    at=datetime(2026, 5, 1), tutor_rate_individual=Decimal("30000"),
    tutor_rate_group=Decimal("35000"), transport_allowance=Decimal("10000"),
    materials_cap_per_hour=Decimal("5000"), client_rate_individual=Decimal("60000"),
    client_rate_group=Decimal("45000"), extra_hour_price=Decimal("40000"), cut_days=[15, 30],
    registration_offset_days=1, approval_deadline_offset_days=0, max_upload_mb=5)
calc = FeeCalculator()


def test_in_person_two_hours_with_materials() -> None:
    r = calc.calculate(is_group=False, duration_minutes=120, modality=Modality.IN_PERSON,
                       materials_amount=Decimal("8000"), snapshot=SNAP)
    assert r.fee_amount == Decimal("60000.00")
    assert r.transport == Decimal("10000.00")
    assert r.total_amount == Decimal("78000.00")


def test_virtual_ninety_minutes() -> None:
    r = calc.calculate(is_group=False, duration_minutes=90, modality=Modality.VIRTUAL,
                       materials_amount=0, snapshot=SNAP)
    assert r.transport == Decimal("0.00")
    assert r.total_amount == Decimal("45000.00")


def test_group_rate_applied() -> None:
    r = calc.calculate(is_group=True, duration_minutes=60, modality=Modality.VIRTUAL,
                       materials_amount=0, snapshot=SNAP)
    assert r.hourly_rate == Decimal("35000.00") and r.total_amount == Decimal("35000.00")


def test_materials_cap_for_two_hours() -> None:
    r = calc.calculate(is_group=False, duration_minutes=120, modality=Modality.VIRTUAL,
                       materials_amount=Decimal("10000"), snapshot=SNAP)
    assert r.max_materials == Decimal("10000.00")
    with pytest.raises(BusinessRuleViolation) as exc:
        calc.calculate(is_group=False, duration_minutes=120, modality=Modality.VIRTUAL,
                       materials_amount=Decimal("12000"), snapshot=SNAP)
    assert exc.value.code == "MATERIALS_CAP_EXCEEDED"
    assert "$10.000" in exc.value.message


def test_rounding_half_up() -> None:
    snap = SettingsSnapshot(**{**SNAP.__dict__, "tutor_rate_individual": Decimal("33333.33")})
    r = calc.calculate(is_group=False, duration_minutes=45, modality=Modality.VIRTUAL,
                       materials_amount=0, snapshot=snap)
    assert r.fee_amount == Decimal("25000.00")  # 33333.33 × 0.75 = 24999.9975 → 25000.00


@pytest.mark.parametrize("minutes", [0, 10, 495, 600])
def test_invalid_duration(minutes: int) -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        calc.calculate(is_group=False, duration_minutes=minutes, modality=Modality.VIRTUAL,
                       materials_amount=0, snapshot=SNAP)
    assert exc.value.code == "INVALID_DURATION"
