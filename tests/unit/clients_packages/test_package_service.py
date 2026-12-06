from datetime import date
from decimal import Decimal

import pytest

from app.core.exceptions import BusinessRuleViolation, PermissionDenied
from app.modules.clients_packages.models import PackageType, SettlementMethod
from app.modules.clients_packages.schemas import PackageCreate, SettleDebtRequest
from app.modules.notifications.models import NotificationType
from app.modules.settings.models import SettingKey
from tests.fakes.world import World


@pytest.fixture
def w() -> World:
    return World()


def test_value_uses_current_rate_by_type(w: World) -> None:
    ind = w.make_package(minutes=240)
    grp = w.make_package(minutes=240, group=True)
    assert ind.total_value == Decimal("240000.00")  # 4 h × 60.000
    assert grp.total_value == Decimal("180000.00")  # 4 h × 45.000
    assert ind.applied_rate_per_hour == Decimal("60000.00")


def test_later_rate_change_does_not_alter_package(w: World) -> None:
    pkg = w.make_package(minutes=120)
    from datetime import timedelta
    w.settings.change(w.owner, SettingKey.CLIENT_RATE_INDIVIDUAL, "70000")
    w.clock.set(w.clock.now_utc() + timedelta(minutes=1))
    assert w.packages.get(w.owner, pkg.id).total_value == Decimal("120000.00")
    assert w.packages.quote(PackageType.INDIVIDUAL, 60).total_value == Decimal("70000.00")


def test_only_owner_creates_and_settles(w: World) -> None:
    client = w.make_client()
    student = w.make_student(client.id)
    data = PackageCreate(client_id=client.id, package_type=PackageType.INDIVIDUAL,
                         purchased_minutes=60, student_ids=[student.id],
                         tutor_ids=[w.tutor_user.id])
    with pytest.raises(PermissionDenied):
        w.packages.create(w.accountant, data)
    pkg = w.packages.create(w.owner, data)
    with pytest.raises(PermissionDenied):
        w.packages.mark_paid(w.accountant, pkg.id, date(2026, 5, 1))
    with pytest.raises(PermissionDenied):
        w.packages.settle_debt(w.accountant, pkg.id, SettleDebtRequest(
            method=SettlementMethod.EXTRA_CHARGE, minutes=60))


def test_students_must_belong_to_client(w: World) -> None:
    c1, c2 = w.make_client("Uno"), w.make_client("Dos")
    s2 = w.make_student(c2.id)
    with pytest.raises(BusinessRuleViolation):
        w.packages.create(w.owner, PackageCreate(
            client_id=c1.id, package_type=PackageType.INDIVIDUAL, purchased_minutes=60,
            student_ids=[s2.id], tutor_ids=[w.tutor_user.id]))


def test_tutors_must_be_active_tutors(w: World) -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        w.make_package(tutor_ids=[w.accountant_user.id])
    assert exc.value.code == "INVALID_TUTOR"


def test_consume_activates_alert_and_notifies_owner(w: World) -> None:
    pkg = w.make_package(minutes=240)
    r = w.packages.consume(pkg.id, 180)
    assert not r.alert_activated
    r = w.packages.consume(pkg.id, 120)
    assert r.alert_activated and r.balance_minutes == -60
    alerts = w.notification_repo.of_type(NotificationType.DEBT_ALERT)
    assert [n.recipient_id for n in alerts] == [w.owner_user.id]
    assert [p.id for p in w.packages.list_alerts(w.accountant)] == [pkg.id]


def test_settle_extra_charge_snapshot_price(w: World) -> None:
    pkg = w.make_package(minutes=60)
    w.packages.consume(pkg.id, 90)
    s = w.packages.settle_debt(w.owner, pkg.id, SettleDebtRequest(
        method=SettlementMethod.EXTRA_CHARGE, minutes=30))
    assert s.unit_price_per_hour == Decimal("40000.00")
    assert s.amount == Decimal("20000.00")
    assert w.packages.list_alerts(w.owner) == []
    paid = w.packages.mark_settlement_paid(w.owner, s.id, date(2026, 5, 10))
    assert paid.payment_status == "PAID"


def test_deduct_target_must_be_active_same_client(w: World) -> None:
    client = w.make_client()
    old = w.make_package(minutes=60, client=client)
    other = w.make_package(minutes=600)  # otro cliente
    w.packages.consume(old.id, 120)
    with pytest.raises(BusinessRuleViolation):
        w.packages.settle_debt(w.owner, old.id, SettleDebtRequest(
            method=SettlementMethod.DEDUCT_FROM_NEW, minutes=60, target_package_id=other.id))
    new = w.make_package(minutes=600, client=client)
    w.packages.settle_debt(w.owner, old.id, SettleDebtRequest(
        method=SettlementMethod.DEDUCT_FROM_NEW, minutes=60, target_package_id=new.id))
    assert w.packages.get(w.owner, old.id).status == "CLOSED"
    assert w.packages.get(w.owner, new.id).balance_minutes == 540


def test_get_for_tutor_requires_assignment(w: World) -> None:
    pkg = w.make_package()
    assert w.packages.get_for_tutor(pkg.id, w.tutor_user.id).label.startswith(f"#{pkg.id}")
    with pytest.raises(BusinessRuleViolation) as exc:
        w.packages.get_for_tutor(pkg.id, w.tutor2_user.id)
    assert exc.value.code == "PACKAGE_NOT_ASSIGNED"
    assert [o.id for o in w.packages.options_for_tutor(w.tutor_user.id)] == [pkg.id]
    assert w.packages.options_for_tutor(w.tutor2_user.id) == []


def test_audit_recorded_on_create(w: World) -> None:
    w.make_package()
    assert any(e["action"] == "PACKAGE_CREATED" for e in w.audit.entries)


def test_debt_alert_message_is_clear(w: World) -> None:
    zero = w.make_package(minutes=120)
    w.packages.consume(zero.id, 120)
    debt = w.make_package(minutes=60)
    w.packages.consume(debt.id, 150)
    w.packages.consume(debt.id, 60)  # ya activa: no repite la notificación
    messages = [n.message for n in w.notification_repo.of_type(NotificationType.DEBT_ALERT)]
    assert len(messages) == 2
    assert "se quedó sin horas disponibles" in messages[0] and "0 min" not in messages[0]
    assert "quedó en deuda de 1 h 30 min" in messages[1]
