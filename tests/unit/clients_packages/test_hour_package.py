from datetime import date, datetime
from decimal import Decimal

import pytest

from app.core.exceptions import BusinessRuleViolation, InvalidStateTransition
from app.modules.clients_packages.models import (
    HourPackage,
    PackageStatus,
    PackageType,
    PaymentStatus,
    SettlementMethod,
)

NOW = datetime(2026, 5, 10, 15)


def _pkg(minutes: int = 240, ptype: PackageType = PackageType.INDIVIDUAL,
         students: list[int] | None = None, pid: int = 1, client_id: int = 1) -> HourPackage:
    p = HourPackage.create(client_id=client_id, package_type=ptype, purchased_minutes=minutes,
                           rate_per_hour=Decimal("60000"), student_ids=students or [1],
                           tutor_ids=[7], created_by=1)
    p.id = pid
    return p


def test_value_is_hours_times_rate() -> None:
    p = _pkg(minutes=270)
    assert p.total_value == Decimal("270000.00")
    assert p.balance_minutes == 270


def test_individual_requires_exactly_one_student() -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        _pkg(students=[1, 2])
    assert exc.value.code == "INVALID_PACKAGE_STUDENTS"


def test_group_requires_two_students() -> None:
    with pytest.raises(BusinessRuleViolation):
        _pkg(ptype=PackageType.GROUP, students=[1])
    assert _pkg(ptype=PackageType.GROUP, students=[1, 2]).is_group


def test_requires_a_tutor() -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        HourPackage.create(client_id=1, package_type=PackageType.INDIVIDUAL,
                           purchased_minutes=60, rate_per_hour=Decimal(1), student_ids=[1],
                           tutor_ids=[], created_by=1)
    assert exc.value.code == "PACKAGE_REQUIRES_TUTOR"


def test_minutes_must_be_multiple_of_15() -> None:
    with pytest.raises(BusinessRuleViolation):
        _pkg(minutes=50)


def test_consume_to_zero_activates_alert() -> None:
    p = _pkg(minutes=120)
    assert p.consume(60) is False
    assert p.consume(60) is True
    assert p.balance_minutes == 0 and p.debt_alert_active


def test_consume_to_negative_does_not_block() -> None:
    p = _pkg(minutes=240)
    p.consume(180)
    assert p.consume(120) is True
    assert p.balance_minutes == -60
    assert p.consume(60) is False  # ya estaba activa
    assert p.balance_minutes == -120


def test_restore_above_zero_clears_alert() -> None:
    p = _pkg(minutes=60)
    p.consume(120)
    p.restore(60)
    assert p.debt_alert_active  # saldo 0 sigue en alerta
    p.restore(60)
    assert not p.debt_alert_active and p.balance_minutes == 60


def test_settle_extra_charge() -> None:
    p = _pkg(minutes=60)
    p.consume(150)
    s = p.settle_debt(method=SettlementMethod.EXTRA_CHARGE, minutes=90, decided_by=1, now=NOW,
                      extra_hour_price=Decimal("40000"))
    assert p.balance_minutes == 0 and not p.debt_alert_active
    assert s.amount == Decimal("60000.00")
    assert s.payment_status is PaymentStatus.PENDING
    assert p.status is PackageStatus.ACTIVE


def test_settle_deduct_from_new_closes_origin() -> None:
    old = _pkg(minutes=60, pid=1)
    new = _pkg(minutes=600, pid=2)
    old.consume(120)
    s = old.settle_debt(method=SettlementMethod.DEDUCT_FROM_NEW, minutes=60, decided_by=1,
                        now=NOW, target=new)
    assert old.status is PackageStatus.CLOSED and old.balance_minutes == 0
    assert new.balance_minutes == 540
    assert s.target_package_id == 2 and s.amount is None


def test_settle_minutes_must_match_debt() -> None:
    p = _pkg(minutes=60)
    p.consume(120)
    with pytest.raises(BusinessRuleViolation) as exc:
        p.settle_debt(method=SettlementMethod.EXTRA_CHARGE, minutes=30, decided_by=1, now=NOW,
                      extra_hour_price=Decimal("40000"))
    assert exc.value.code == "SETTLEMENT_MINUTES_MISMATCH"


def test_settle_without_debt_rejected() -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        _pkg().settle_debt(method=SettlementMethod.EXTRA_CHARGE, minutes=60, decided_by=1,
                           now=NOW, extra_hour_price=Decimal(1))
    assert exc.value.code == "NO_DEBT"


def test_target_must_be_same_client() -> None:
    old = _pkg(minutes=60, pid=1)
    other = _pkg(minutes=600, pid=2, client_id=99)
    old.consume(120)
    with pytest.raises(BusinessRuleViolation) as exc:
        old.settle_debt(method=SettlementMethod.DEDUCT_FROM_NEW, minutes=60, decided_by=1,
                        now=NOW, target=other)
    assert exc.value.code == "INVALID_TARGET_PACKAGE"


def test_closed_package_cannot_consume() -> None:
    p = _pkg()
    p.close()
    with pytest.raises(BusinessRuleViolation):
        p.consume(60)
    with pytest.raises(InvalidStateTransition):
        p.close()


def test_mark_paid_rejects_future_and_double() -> None:
    p = _pkg()
    with pytest.raises(BusinessRuleViolation):
        p.mark_paid(date(2026, 6, 1), 1, today=date(2026, 5, 10))
    p.mark_paid(date(2026, 5, 9), 1, today=date(2026, 5, 10))
    assert p.payment_status is PaymentStatus.PAID
    with pytest.raises(InvalidStateTransition):
        p.mark_paid(date(2026, 5, 9), 1, today=date(2026, 5, 10))


def test_reassign_tutors() -> None:
    p = _pkg()
    p.reassign_tutors([7, 8])
    assert sorted(p.tutor_ids) == [7, 8]
    p.reassign_tutors([8])
    assert p.tutor_ids == [8]
