from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from app.core.audit import InMemoryAuditLogger
from app.core.exceptions import BusinessRuleViolation, PermissionDenied
from app.core.security.rbac import Principal, Role
from app.modules.settings.models import SettingKey
from app.modules.settings.services import SettingsService
from tests.fakes.settings import InMemorySettingRepository, seed_settings

OWNER = Principal(id=1, role=Role.OWNER, full_name="Dueña")
ACCOUNTANT = Principal(id=2, role=Role.ACCOUNTANT, full_name="Luis")
T0 = datetime(2026, 5, 1, 12, 0, 0)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def env():  # type: ignore[no-untyped-def]
    repo = InMemorySettingRepository()
    seed_settings(repo, valid_from=T0 - timedelta(days=30))
    clock = Clock()
    audit = InMemoryAuditLogger()
    return SettingsService(repo, audit, now=clock), repo, clock, audit


def test_get_current_value(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    assert svc.get(SettingKey.TUTOR_RATE_INDIVIDUAL) == Decimal("30000.00")
    assert svc.get(SettingKey.CUT_DAYS) == [15, 30]
    assert svc.get(SettingKey.MAX_UPLOAD_MB) == 5


def test_change_creates_new_version_without_touching_previous(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, clock, audit = env
    before = list(repo.rows)
    svc.change(OWNER, SettingKey.TUTOR_RATE_INDIVIDUAL, "32000", reason="Ajuste anual")
    assert len(repo.rows) == len(before) + 1
    old = [r for r in repo.rows if r.setting_key == SettingKey.TUTOR_RATE_INDIVIDUAL.value]
    assert old[0].value == "30000.00"
    assert svc.get(SettingKey.TUTOR_RATE_INDIVIDUAL) == Decimal("32000.00")
    assert audit.entries[-1]["action"] == "SETTING_CHANGED"


def test_value_effective_at_date(env) -> None:  # type: ignore[no-untyped-def]
    svc, _, clock, _ = env
    svc.change(OWNER, SettingKey.TUTOR_RATE_INDIVIDUAL, "32000")
    assert svc.get(SettingKey.TUTOR_RATE_INDIVIDUAL, at=T0 - timedelta(days=1)) \
        == Decimal("30000.00")
    assert svc.get(SettingKey.TUTOR_RATE_INDIVIDUAL, at=T0 + timedelta(seconds=1)) \
        == Decimal("32000.00")


def test_history_ordered_newest_first(env) -> None:  # type: ignore[no-untyped-def]
    svc, _, clock, _ = env
    svc.change(OWNER, SettingKey.TRANSPORT_ALLOWANCE, "11000")
    clock.now = T0 + timedelta(days=1)
    svc.change(OWNER, SettingKey.TRANSPORT_ALLOWANCE, "12000")
    history = svc.history(OWNER, SettingKey.TRANSPORT_ALLOWANCE)
    assert [h.value for h in history] == ["12000.00", "11000.00", "10000.00"]


@pytest.mark.parametrize(("key", "value"), [
    (SettingKey.TUTOR_RATE_INDIVIDUAL, "0"),
    (SettingKey.TUTOR_RATE_INDIVIDUAL, "-5"),
    (SettingKey.TUTOR_RATE_INDIVIDUAL, "abc"),
    (SettingKey.MATERIALS_CAP_PER_HOUR, "-1"),
    (SettingKey.CUT_DAYS, "15,40"),
    (SettingKey.CUT_DAYS, ""),
    (SettingKey.REGISTRATION_OFFSET_DAYS, "-1"),
    (SettingKey.MAX_UPLOAD_MB, "0"),
    (SettingKey.MAX_UPLOAD_MB, "2.5"),
])
def test_invalid_values_rejected(env, key, value) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    with pytest.raises(BusinessRuleViolation):
        svc.change(OWNER, key, value)


def test_cut_days_parsed_and_sorted(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    svc.change(OWNER, SettingKey.CUT_DAYS, "30, 15")
    assert svc.get(SettingKey.CUT_DAYS) == [15, 30]


def test_transport_can_be_zero(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    svc.change(OWNER, SettingKey.TRANSPORT_ALLOWANCE, "0")
    assert svc.get(SettingKey.TRANSPORT_ALLOWANCE) == Decimal("0.00")


def test_cannot_change_retroactively(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    with pytest.raises(BusinessRuleViolation):
        svc.change(OWNER, SettingKey.TUTOR_RATE_GROUP, "35000",
                   valid_from=T0 - timedelta(days=1))


def test_only_owner_can_change(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    with pytest.raises(PermissionDenied):
        svc.change(ACCOUNTANT, SettingKey.TUTOR_RATE_GROUP, "35000")
    with pytest.raises(PermissionDenied):
        svc.history(ACCOUNTANT, SettingKey.TUTOR_RATE_GROUP)


def test_accountant_can_view_current(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    views = svc.list_current(ACCOUNTANT)
    assert {v.key for v in views} == {k.value for k in SettingKey}


def test_snapshot_contains_typed_values(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    snap = svc.snapshot()
    assert snap.tutor_rate_group == Decimal("35000.00")
    assert snap.cut_days == [15, 30]
    assert snap.approval_deadline_offset_days == 0


@pytest.mark.parametrize(("raw", "expected"), [
    ("32.000", "32000.00"), ("$ 1.200.000", "1200000.00"), ("32.000,50", "32000.50"),
    ("32000.5", "32000.50"), ("32000", "32000.00"),
])
def test_money_parsing_colombian_format(env, raw, expected) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    svc.change(OWNER, SettingKey.EXTRA_HOUR_PRICE, raw)
    assert svc.get(SettingKey.EXTRA_HOUR_PRICE) == Decimal(expected)
