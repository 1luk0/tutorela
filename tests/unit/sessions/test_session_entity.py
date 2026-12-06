from datetime import date, datetime
from decimal import Decimal

import pytest

from app.core.exceptions import BusinessRuleViolation, InvalidStateTransition
from app.modules.sessions.fee_calculator import FeeBreakdown, Modality
from app.modules.sessions.models import CheckKind, SessionStatus, TutoringSession

FEES = FeeBreakdown(hourly_rate=Decimal("30000"), transport=Decimal("10000"),
                    materials_cap_per_hour=Decimal("5000"), max_materials=Decimal("10000"),
                    materials_amount=Decimal("0"), fee_amount=Decimal("60000"),
                    total_amount=Decimal("70000"))
TODAY = date(2026, 5, 10)
NOW = datetime(2026, 5, 10, 15)


def _session() -> TutoringSession:
    return TutoringSession.register(tutor_id=3, package_id=1, cut_id=1,
                                    session_date=TODAY, duration_minutes=120,
                                    modality=Modality.IN_PERSON, fees=FEES, today=TODAY)


def test_register_is_pending() -> None:
    s = _session()
    assert s.status is SessionStatus.PENDIENTE_AUDITORIA
    assert s.total_amount == Decimal("70000") and s.original_cut_id == 1


def test_future_date_rejected() -> None:
    with pytest.raises(BusinessRuleViolation) as exc:
        TutoringSession.register(tutor_id=3, package_id=1, cut_id=1,
                                 session_date=date(2026, 5, 11), duration_minutes=60,
                                 modality=Modality.VIRTUAL, fees=FEES, today=TODAY)
    assert exc.value.code == "FUTURE_SESSION_DATE"


def test_tutor_edit_window() -> None:
    s = _session()
    assert s.tutor_can_modify(TODAY, date(2026, 5, 14), cut_open=True)
    assert not s.tutor_can_modify(date(2026, 5, 15), date(2026, 5, 14), cut_open=True)
    s.set_check(CheckKind.PLANNING, True, 2, NOW)
    assert not s.tutor_can_modify(TODAY, date(2026, 5, 14), cut_open=True)


def test_check_records_author_and_unset_clears() -> None:
    s = _session()
    assert s.set_check(CheckKind.FEEDBACK, True, 2, NOW)
    assert s.feedback_verified_by == 2 and s.feedback_verified_at == NOW
    assert not s.set_check(CheckKind.FEEDBACK, True, 2, NOW)
    s.set_check(CheckKind.FEEDBACK, False, 2, NOW)
    assert s.feedback_verified_by is None


def test_approve_requires_both_checks() -> None:
    s = _session()
    s.set_check(CheckKind.PLANNING, True, 2, NOW)
    with pytest.raises(BusinessRuleViolation):
        s.approve(10)
    s.set_check(CheckKind.FEEDBACK, True, 2, NOW)
    s.approve(10)
    assert s.status is SessionStatus.APROBADA and s.invoice_id == 10


def test_approved_and_settled_are_immutable() -> None:
    s = _session()
    s.set_check(CheckKind.PLANNING, True, 2, NOW)
    s.set_check(CheckKind.FEEDBACK, True, 2, NOW)
    s.approve(10)
    with pytest.raises(InvalidStateTransition):
        s.edit(session_date=TODAY, duration_minutes=60, modality=Modality.VIRTUAL, fees=FEES,
               today=TODAY)
    with pytest.raises(InvalidStateTransition):
        s.delete(NOW)
    with pytest.raises(InvalidStateTransition):
        s.defer(2)
    s.settle()
    assert s.status is SessionStatus.LIQUIDADA
    with pytest.raises(InvalidStateTransition):
        s.settle()


def test_defer_keeps_checks_and_changes_cut() -> None:
    s = _session()
    s.set_check(CheckKind.PLANNING, True, 2, NOW)
    s.defer(2)
    assert s.status is SessionStatus.APLAZADA and s.cut_id == 2 and s.original_cut_id == 1
    assert s.planning_verified
    s.defer(3)
    assert s.cut_id == 3


def test_settle_only_from_approved() -> None:
    with pytest.raises(InvalidStateTransition):
        _session().settle()
