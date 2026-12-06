from datetime import date, datetime

import pytest

from app.core.exceptions import NotFound, PermissionDenied
from app.jobs.registration_reminder import RegistrationReminderJob
from app.modules.notifications.models import NotificationType
from app.modules.notifications.schemas import ManualNotice
from tests.fakes.users import make_user
from tests.fakes.world import World


def _world(day: date) -> World:
    return World(now=datetime(day.year, day.month, day.day, 13), today=day)


def _reminders(w: World) -> list:  # type: ignore[type-arg]
    return w.notification_repo.of_type(NotificationType.REGISTRATION_REMINDER)


def test_reminder_only_to_active_tutors_without_sessions() -> None:
    w = _world(date(2026, 5, 10))
    from app.core.security.rbac import Role
    make_user(w.user_repo, Role.TUTOR, "Inactivo", active=False)
    pkg = w.make_package()
    w.register(pkg.id)  # Ana tiene clases
    w.clock.set(datetime(2026, 5, 14, 13), date(2026, 5, 14))
    lines = RegistrationReminderJob.run_with(w)  # type: ignore[arg-type]
    assert [n.recipient_id for n in _reminders(w)] == [w.tutor2_user.id]
    assert "1 tutores" in lines[0]


def test_reminder_only_on_deadline_day_and_idempotent() -> None:
    w = _world(date(2026, 5, 13))
    w.cut_calendar.ensure_cuts()
    RegistrationReminderJob.run_with(w)  # type: ignore[arg-type]
    assert _reminders(w) == []
    w.clock.set(datetime(2026, 5, 14, 13), date(2026, 5, 14))
    RegistrationReminderJob.run_with(w)  # type: ignore[arg-type]
    RegistrationReminderJob.run_with(w)  # type: ignore[arg-type]
    assert len(_reminders(w)) == 2  # Ana y Pedro, una sola vez


def test_send_manual_requires_auditor_role() -> None:
    w = _world(date(2026, 5, 10))
    notice = ManualNotice(tutor_ids=[w.tutor_user.id], title="Novedad",
                          message="Recuerda registrar la clase del martes")
    with pytest.raises(PermissionDenied):
        w.notifications.send_manual(w.tutor, notice)
    assert w.notifications.send_manual(w.accountant, notice) == 1
    assert w.notifications.unread_count(w.tutor) == 1


def test_mark_read_only_by_recipient() -> None:
    w = _world(date(2026, 5, 10))
    w.notifications.send_manual(w.owner, ManualNotice(
        tutor_ids=[w.tutor_user.id, w.tutor2_user.id], title="Aviso", message="Mensaje"))
    mine = w.notifications.list_for(w.tutor)[0]
    with pytest.raises(NotFound):
        w.notifications.mark_read(w.tutor2, mine.id)
    assert w.notifications.mark_read(w.tutor, mine.id).is_read
    assert w.notifications.unread_count(w.tutor) == 0
    assert w.notifications.mark_all_read(w.tutor2) == 1


def test_manual_notice_only_to_active_tutors() -> None:
    from app.core.exceptions import BusinessRuleViolation
    w = _world(date(2026, 5, 10))
    with pytest.raises(BusinessRuleViolation):
        w.notifications.send_manual(w.owner, ManualNotice(
            tutor_ids=[w.accountant_user.id], title="Aviso", message="Mensaje"))
