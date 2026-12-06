from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.exceptions import (
    BusinessRuleViolation,
    InvalidStateTransition,
    NotFound,
    PermissionDenied,
    StaleVersion,
)
from app.modules.notifications.models import NotificationType
from app.modules.sessions.schemas import ChecksUpdate, SessionUpdate
from tests.fakes.world import World


@pytest.fixture
def w() -> World:
    return World(now=datetime(2026, 5, 10, 15), today=date(2026, 5, 10))


def test_register_example_v4(w: World) -> None:
    pkg = w.make_package(minutes=240)
    r = w.register(pkg.id, duration=120, modality="IN_PERSON", materials="8.000")
    assert r.session.total_amount == Decimal("78000.00")
    assert r.cut_date == date(2026, 5, 15) and not r.deferred_to_next
    assert r.package_balance_minutes == 120 and not r.debt_alert


def test_negative_balance_alerts_without_blocking(w: World) -> None:
    pkg = w.make_package(minutes=60)
    r = w.register(pkg.id, duration=120)
    assert r.package_balance_minutes == -60 and r.debt_alert
    assert w.notification_repo.of_type(NotificationType.DEBT_ALERT)


def test_rejects_future_date_and_bad_duration(w: World) -> None:
    pkg = w.make_package()
    with pytest.raises(BusinessRuleViolation):
        w.register(pkg.id, day=date(2026, 5, 11))
    from pydantic import ValidationError
    with pytest.raises(ValidationError):  # el schema rechaza antes de llegar al dominio
        w.register(pkg.id, duration=495)


def test_rejects_unassigned_or_closed_package(w: World) -> None:
    pkg = w.make_package()
    with pytest.raises(BusinessRuleViolation) as exc:
        w.register(pkg.id, actor=w.tutor2)
    assert exc.value.code == "PACKAGE_NOT_ASSIGNED"
    w.packages.close(w.owner, pkg.id)
    with pytest.raises(BusinessRuleViolation) as exc:
        w.register(pkg.id)
    assert exc.value.code == "PACKAGE_CLOSED"


def test_materials_cap_rejected_with_max(w: World) -> None:
    pkg = w.make_package()
    with pytest.raises(BusinessRuleViolation) as exc:
        w.register(pkg.id, duration=120, materials="12000")
    assert exc.value.code == "MATERIALS_CAP_EXCEEDED" and "$10.000" in exc.value.message


def test_after_deadline_goes_to_next_cut(w: World) -> None:
    w.clock.set(datetime(2026, 5, 15, 15), date(2026, 5, 15))
    pkg = w.make_package()
    r = w.register(pkg.id, day=date(2026, 5, 12))
    assert r.cut_date == date(2026, 5, 30) and r.deferred_to_next


def test_delete_restores_balance(w: World) -> None:
    pkg = w.make_package(minutes=240)
    r = w.register(pkg.id, duration=120)
    w.sessions.delete(w.tutor, r.session.id)
    assert w.packages.get(w.owner, pkg.id).balance_minutes == 240
    with pytest.raises(NotFound):
        w.sessions.get(w.tutor, r.session.id)


def _update(r, **kw):  # type: ignore[no-untyped-def]
    data = {"session_date": r.session.session_date, "duration_minutes": 60,
            "modality": "VIRTUAL", "materials_amount": "0", "version": r.session.version}
    data.update(kw)
    return SessionUpdate(**data)


def test_tutor_edit_adjusts_balance_and_amounts(w: World) -> None:
    pkg = w.make_package(minutes=240)
    r = w.register(pkg.id, duration=120)
    s = w.sessions.edit(w.tutor, r.session.id, _update(r, duration_minutes=60))
    assert s.total_amount == Decimal("30000.00")
    assert w.packages.get(w.owner, pkg.id).balance_minutes == 180


def test_tutor_cannot_edit_after_deadline_or_with_checks(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.sessions.set_checks(w.accountant, r.session.id, ChecksUpdate(
        planning_verified=True, feedback_verified=False))
    with pytest.raises(BusinessRuleViolation) as exc:
        w.sessions.edit(w.tutor, r.session.id, _update(r))
    assert exc.value.code == "EDIT_WINDOW_CLOSED"
    r2 = w.register(pkg.id, duration=60)
    w.clock.set(datetime(2026, 5, 15, 15), date(2026, 5, 15))
    with pytest.raises(BusinessRuleViolation):
        w.sessions.delete(w.tutor, r2.session.id)


def test_auditor_correction_requires_reason_audits_and_notifies(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id, duration=120)
    with pytest.raises(BusinessRuleViolation) as exc:
        w.sessions.edit(w.accountant, r.session.id, _update(r))
    assert exc.value.code == "REASON_REQUIRED"
    w.sessions.edit(w.accountant, r.session.id, _update(r, reason="Duración real 1 hora"))
    entry = next(e for e in w.audit.entries if e["action"] == "SESSION_CORRECTED")
    assert entry["before"]["duration_minutes"] == 120
    assert entry["after"]["duration_minutes"] == 60
    assert entry["reason"] == "Duración real 1 hora"
    notes = w.notification_repo.of_type(NotificationType.SESSION_CORRECTED)
    assert [n.recipient_id for n in notes] == [w.tutor_user.id]


def test_stale_version_rejected(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    with pytest.raises(StaleVersion):
        w.sessions.edit(w.tutor, r.session.id, _update(r, version=99))


def test_tutor_cannot_see_or_edit_others(w: World) -> None:
    pkg = w.make_package(tutor_ids=None)
    r = w.register(pkg.id)
    with pytest.raises(NotFound):
        w.sessions.get(w.tutor2, r.session.id)
    with pytest.raises(NotFound):
        w.sessions.edit(w.tutor2, r.session.id, _update(r))
    assert w.sessions.list_for_tutor(w.tutor2) == []
    assert len(w.sessions.list_for_tutor(w.tutor)) == 1


def test_approved_session_is_immutable_for_auditor(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.sessions.set_checks(w.accountant, r.session.id, ChecksUpdate(
        planning_verified=True, feedback_verified=True))
    cut = w.cut_calendar.get(r.cut_id)
    w.sessions.approve_and_defer(cut.id, w.tutor_user.id, cut.id + 1, lambda s: 77)
    with pytest.raises(InvalidStateTransition):
        w.sessions.edit(w.accountant, r.session.id, _update(r, reason="cambio tarde"))


def test_quote_reports_cap_error_without_raising(w: World) -> None:
    pkg = w.make_package()
    from app.modules.sessions.fee_calculator import Modality
    q = w.sessions.quote(w.tutor, pkg.id, 120, Modality.IN_PERSON, Decimal("12000"))
    assert q.error and "$10.000" in q.error
    q = w.sessions.quote(w.tutor, pkg.id, 120, Modality.IN_PERSON, Decimal("8000"))
    assert q.error is None and q.total_amount == Decimal("78000.00")


def test_only_tutor_registers(w: World) -> None:
    pkg = w.make_package()
    with pytest.raises(PermissionDenied):
        w.register(pkg.id, actor=w.accountant)
    _ = timedelta


def test_rate_change_keeps_previous_sessions_snapshot() -> None:
    """V14: las clases ya registradas conservan la tarifa vigente al registrarlas."""
    from datetime import datetime, timedelta
    from decimal import Decimal

    from app.modules.settings.models import SettingKey
    from tests.fakes.world import World

    w = World()
    package = w.make_package(minutes=600)
    before = w.register(package.id, duration=60, modality="VIRTUAL").session
    assert before.applied_hourly_rate == Decimal("30000.00")
    w.settings.change(w.owner, SettingKey.TUTOR_RATE_INDIVIDUAL, "32000",
                      reason="Ajuste anual de tarifa")
    w.clock.set(w.clock.now_utc() + timedelta(minutes=1), w.clock.today())
    after = w.register(package.id, duration=60, modality="VIRTUAL").session
    assert after.applied_hourly_rate == Decimal("32000.00")
    assert w.sessions.get(w.tutor, before.id).total_amount == Decimal("30000.00")
    history = w.settings.history(w.owner, SettingKey.TUTOR_RATE_INDIVIDUAL)
    assert len(history) == 2 and isinstance(history[0].valid_from, datetime)
