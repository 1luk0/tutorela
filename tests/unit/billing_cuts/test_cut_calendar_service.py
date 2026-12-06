from datetime import date, datetime, timedelta

import pytest

from app.core.audit import InMemoryAuditLogger
from app.core.security.rbac import Principal, Role
from app.modules.billing_cuts.models import CutStatus
from app.modules.billing_cuts.services import CutCalendarService, CutQueryAdapter
from app.modules.settings.models import SettingKey
from app.modules.settings.services import SettingsService
from tests.fakes.cuts import InMemoryPayCutRepository
from tests.fakes.infra import FakeClock
from tests.fakes.settings import InMemorySettingRepository, seed_settings


@pytest.fixture
def env():  # type: ignore[no-untyped-def]
    clock = FakeClock(datetime(2026, 5, 10, 15, 0), date(2026, 5, 10))
    srepo = InMemorySettingRepository()
    seed_settings(srepo, datetime(2026, 1, 1))
    settings = SettingsService(srepo, InMemoryAuditLogger(), now=clock.now_utc)
    cuts = InMemoryPayCutRepository()
    return CutCalendarService(cuts, settings, clock), cuts, clock, settings


def test_ensure_cuts_creates_current_and_next(env) -> None:  # type: ignore[no-untyped-def]
    svc, cuts, *_ = env
    current, nxt = svc.ensure_cuts()
    assert current.cut_date == date(2026, 5, 15)
    assert nxt.period_start == date(2026, 5, 16)
    assert nxt.cut_date == date(2026, 5, 30)
    svc.ensure_cuts()
    assert len(cuts.items) == 2  # idempotente


def test_registration_after_deadline_goes_to_next_cut(env) -> None:  # type: ignore[no-untyped-def]
    svc, _, clock, _ = env
    cut = svc.cut_for_registration(date(2026, 5, 12), today=date(2026, 5, 15))
    assert cut.cut_date == date(2026, 5, 30)


def test_registration_on_closed_cut_goes_to_next(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    first = svc.ensure_cut_for(date(2026, 5, 3))
    first.close(datetime(2026, 5, 16, 6, 0))
    cut = svc.cut_for_registration(date(2026, 5, 3), today=date(2026, 5, 4))
    assert cut.id != first.id


def test_adapter_returns_cut_refs(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    adapter = CutQueryAdapter(svc)
    ref = adapter.cut_for_registration(date(2026, 5, 10), today=date(2026, 5, 10))
    assert ref.cut_date == date(2026, 5, 15) and ref.is_open
    assert adapter.next_cut(ref.id).cut_date == date(2026, 5, 30)
    assert adapter.get(ref.id).id == ref.id


def test_changed_cut_days_do_not_overlap_existing(env) -> None:  # type: ignore[no-untyped-def]
    svc, _, clock, settings = env
    first = svc.ensure_cut_for(date(2026, 5, 10))  # 1–15 mayo
    settings.change(Principal(id=1, role=Role.OWNER, full_name="D"), SettingKey.CUT_DAYS,
                    "10, 25")
    nxt = svc.ensure_cut_for(date(2026, 5, 20))
    assert nxt.period_start == first.period_end + timedelta(days=1)
    assert nxt.cut_date == date(2026, 5, 25)
    assert first.status == CutStatus.OPEN
