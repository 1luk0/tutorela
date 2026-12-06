from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.shared.cut_calendar import CutCalendar

BOGOTA = ZoneInfo("America/Bogota")


@pytest.fixture
def cal() -> CutCalendar:
    return CutCalendar(cut_days=[15, 30], registration_offset_days=1,
                       approval_deadline_offset_days=0, tz=BOGOTA)


@pytest.mark.parametrize(("day", "start", "cut"), [
    (date(2026, 3, 1), date(2026, 3, 1), date(2026, 3, 15)),
    (date(2026, 3, 15), date(2026, 3, 1), date(2026, 3, 15)),
    (date(2026, 3, 16), date(2026, 3, 16), date(2026, 3, 30)),
    (date(2026, 3, 30), date(2026, 3, 16), date(2026, 3, 30)),
    # el día 31 pertenece al periodo siguiente (corte del 15 del mes siguiente)
    (date(2026, 3, 31), date(2026, 3, 31), date(2026, 4, 15)),
])
def test_period_boundaries(cal: CutCalendar, day: date, start: date, cut: date) -> None:
    period = cal.period_for(day)
    assert period.period_start == start
    assert period.cut_date == cut
    assert period.period_end == cut


def test_february_normal_year_uses_last_day(cal: CutCalendar) -> None:
    period = cal.period_for(date(2026, 2, 20))
    assert period.cut_date == date(2026, 2, 28)
    assert period.registration_deadline == date(2026, 2, 27)


def test_february_leap_year_uses_29(cal: CutCalendar) -> None:
    period = cal.period_for(date(2028, 2, 20))
    assert period.cut_date == date(2028, 2, 29)
    assert period.registration_deadline == date(2028, 2, 28)


def test_march_after_february_starts_on_first(cal: CutCalendar) -> None:
    period = cal.period_for(date(2026, 3, 1))
    assert period.period_start == date(2026, 3, 1)


def test_year_end_rolls_to_january(cal: CutCalendar) -> None:
    period = cal.period_for(date(2026, 12, 31))
    assert period.cut_date == date(2027, 1, 15)
    assert period.period_start == date(2026, 12, 31)


def test_registration_deadline_is_day_before_cut(cal: CutCalendar) -> None:
    assert cal.period_for(date(2026, 5, 3)).registration_deadline == date(2026, 5, 14)
    assert cal.period_for(date(2026, 5, 20)).registration_deadline == date(2026, 5, 29)


def test_approval_deadline_same_day_end_of_day_in_utc(cal: CutCalendar) -> None:
    period = cal.period_for(date(2026, 5, 3))
    # 15/05/2026 23:59:59 en Bogotá (UTC-5) = 16/05/2026 04:59:59 UTC
    assert period.approval_deadline == datetime(2026, 5, 16, 4, 59, 59)
    assert period.approval_deadline_local.date() == date(2026, 5, 15)


def test_approval_deadline_with_offset() -> None:
    cal = CutCalendar(cut_days=[15, 30], registration_offset_days=1,
                      approval_deadline_offset_days=2, tz=BOGOTA)
    assert cal.period_for(date(2026, 5, 3)).approval_deadline_local.date() == date(2026, 5, 17)


def test_next_period(cal: CutCalendar) -> None:
    first = cal.period_for(date(2026, 1, 10))
    second = cal.next_period(first)
    third = cal.next_period(second)
    assert second.period_start == date(2026, 1, 16)
    assert second.cut_date == date(2026, 1, 30)
    assert third.period_start == date(2026, 1, 31)
    assert third.cut_date == date(2026, 2, 15)


def test_period_for_registration_before_deadline(cal: CutCalendar) -> None:
    period = cal.period_for_registration(date(2026, 5, 10), today=date(2026, 5, 14))
    assert period.cut_date == date(2026, 5, 15)


def test_period_for_registration_after_deadline_goes_to_next(cal: CutCalendar) -> None:
    period = cal.period_for_registration(date(2026, 5, 10), today=date(2026, 5, 15))
    assert period.cut_date == date(2026, 5, 30)


def test_old_session_goes_to_current_open_period(cal: CutCalendar) -> None:
    period = cal.period_for_registration(date(2026, 3, 2), today=date(2026, 5, 20))
    assert period.cut_date == date(2026, 5, 30)


def test_custom_cut_days() -> None:
    cal = CutCalendar(cut_days=[10, 25], registration_offset_days=2,
                      approval_deadline_offset_days=0, tz=BOGOTA)
    period = cal.period_for(date(2026, 6, 11))
    assert period.period_start == date(2026, 6, 11)
    assert period.cut_date == date(2026, 6, 25)
    assert period.registration_deadline == date(2026, 6, 23)


def test_invalid_configuration() -> None:
    with pytest.raises(ValueError):
        CutCalendar(cut_days=[], registration_offset_days=1, approval_deadline_offset_days=0,
                    tz=BOGOTA)
    with pytest.raises(ValueError):
        CutCalendar(cut_days=[0, 32], registration_offset_days=1,
                    approval_deadline_offset_days=0, tz=BOGOTA)
