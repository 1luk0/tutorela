from datetime import date, datetime

import pytest

from app.core.exceptions import PermissionDenied
from app.modules.sessions.schemas import ChecksUpdate
from tests.fakes.world import World


@pytest.fixture
def w() -> World:
    return World(now=datetime(2026, 5, 10, 15), today=date(2026, 5, 10))


def test_checks_record_author_and_time(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    s = w.check(r.session.id, planning=True, feedback=False)
    assert s.planning_verified_by == w.accountant_user.id
    assert s.planning_verified_at == datetime(2026, 5, 10, 15)
    assert s.feedback_verified_by is None


def test_only_auditors_set_checks(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    with pytest.raises(PermissionDenied):
        w.sessions.set_checks(w.tutor, r.session.id, ChecksUpdate(
            planning_verified=True, feedback_verified=True))
    s = w.sessions.set_checks(w.owner, r.session.id, ChecksUpdate(
        planning_verified=True, feedback_verified=True))
    assert s.is_ready


def test_defer_pending_moves_to_next_cut_keeping_checks(w: World) -> None:
    pkg = w.make_package()
    r = w.register(pkg.id)
    w.check(r.session.id, planning=True, feedback=False)
    nxt = w.cut_query.next_cut(r.cut_id)
    assert w.sessions.defer_pending(r.cut_id, nxt.id) == 1
    s = w.sessions.get(w.accountant, r.session.id)
    assert s.status == "APLAZADA" and s.cut_id == nxt.id and s.original_cut_id == r.cut_id
    assert s.planning_verified


def test_approve_and_defer_uses_single_invoice(w: World) -> None:
    pkg = w.make_package(minutes=600)
    ids = [w.register(pkg.id, duration=60).session.id for _ in range(3)]
    for i in ids[:2]:
        w.check(i)
    calls = []
    out = w.sessions.approve_and_defer(w.sessions.get(w.tutor, ids[0]).cut_id,
                                       w.tutor_user.id, 999,
                                       lambda ss: calls.append(len(ss)) or 42)
    assert calls == [2] and len(out.approved) == 2 and out.deferred == 1
    assert {s.invoice_id for s in out.approved} == {42}
