from datetime import date, datetime

import pytest

from app.core.exceptions import BusinessRuleViolation, Conflict, PermissionDenied
from app.modules.billing_cuts.models import CutStatus
from tests.fakes.world import World


@pytest.fixture
def w() -> World:
    return World(now=datetime(2026, 5, 10, 15), today=date(2026, 5, 10))


def test_approve_splits_ready_and_deferred(w: World) -> None:
    pkg = w.make_package(minutes=600)
    ok = w.register(pkg.id, duration=120)
    half = w.register(pkg.id, duration=60)
    w.check(ok.session.id)
    w.check(half.session.id, planning=True, feedback=False)
    result = w.cuts.approve_tutor(w.accountant, ok.cut_id, w.tutor_user.id)
    assert result.approved_sessions == 1 and result.deferred_sessions == 1
    assert result.invoice is not None and result.invoice.number == "CC-2026-000001"
    s_ok = w.sessions.get(w.accountant, ok.session.id)
    s_half = w.sessions.get(w.accountant, half.session.id)
    assert s_ok.status == "APROBADA" and s_ok.invoice_id == result.invoice.id
    assert s_half.status == "APLAZADA" and s_half.cut_id != ok.cut_id
    assert s_half.planning_verified  # conserva sus checks


def test_approve_twice_conflict(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.check(r.session.id)
    w.cuts.approve_tutor(w.accountant, r.cut_id, w.tutor_user.id)
    with pytest.raises(Conflict):
        w.cuts.approve_tutor(w.owner, r.cut_id, w.tutor_user.id)


def test_approve_after_deadline_rejected(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.check(r.session.id)
    w.clock.set(datetime(2026, 5, 16, 5, 1), date(2026, 5, 16))  # 00:01 del 16 en Bogotá
    with pytest.raises(BusinessRuleViolation) as exc:
        w.cuts.approve_tutor(w.accountant, r.cut_id, w.tutor_user.id)
    assert exc.value.code == "APPROVAL_DEADLINE_PASSED"


def test_no_ready_sessions_no_invoice(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    result = w.cuts.approve_tutor(w.accountant, r.cut_id, w.tutor_user.id)
    assert result.invoice is None and result.deferred_sessions == 1
    assert w.invoice_repo.items == {}


def test_close_expired_is_idempotent_and_defers_all(w: World) -> None:
    pkg = w.make_package(minutes=600)
    a = w.register(pkg.id)
    b = w.register(pkg.id, duration=60)
    w.check(a.session.id)
    w.clock.set(datetime(2026, 5, 16, 6), date(2026, 5, 16))
    assert w.cuts.close_expired() == 1
    assert w.cuts.close_expired() == 0
    cut = w.cut_calendar.get(a.cut_id)
    assert cut.status is CutStatus.CLOSED
    for r in (a, b):
        s = w.sessions.get(w.accountant, r.session.id)
        assert s.status == "APLAZADA" and s.cut_id != a.cut_id


def test_close_expired_handles_chained_cuts(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.cut_calendar.ensure_cuts()
    w.clock.set(datetime(2026, 6, 2, 6), date(2026, 6, 2))  # vencen los cortes 15 y 30
    assert w.cuts.close_expired() == 2
    s = w.sessions.get(w.accountant, r.session.id)
    assert w.cut_calendar.get(s.cut_id).cut_date == date(2026, 6, 15)


def test_checks_only_with_open_cut(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.clock.set(datetime(2026, 5, 16, 6), date(2026, 5, 16))
    with pytest.raises(BusinessRuleViolation) as exc:
        w.check(r.session.id)
    assert exc.value.code == "CUT_CLOSED"


def test_audit_summary_counts(w: World) -> None:
    pkg = w.make_package(minutes=600)
    a = w.register(pkg.id, duration=120)
    w.register(pkg.id, duration=60)
    w.check(a.session.id)
    audit = w.cuts.audit_summary(w.owner, a.cut_id)  # la Dueña hereda permisos
    row = audit.tutors[0]
    assert (row.sessions, row.ready, row.incomplete, row.approved) == (2, 1, 1, False)
    assert row.estimated_total == a.session.total_amount
    assert audit.approval_open


def test_tutor_cannot_audit(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    with pytest.raises(PermissionDenied):
        w.cuts.audit_summary(w.tutor, r.cut_id)
    with pytest.raises(PermissionDenied):
        w.cuts.approve_tutor(w.tutor, r.cut_id, w.tutor_user.id)
