"""Calendario de cortes quincenales (research.md R-09). Utilidad pura, sin base de datos.

Regla: un periodo termina en su fecha de corte; empieza el día siguiente al corte anterior.
Si el día de corte no existe en el mes (p. ej. 30 en febrero), se usa el último día del mes.
"""

import calendar
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class CutPeriod:
    period_start: date
    cut_date: date
    registration_deadline: date
    approval_deadline: datetime  # UTC sin zona (como se guarda en BD)
    approval_deadline_local: datetime

    @property
    def period_end(self) -> date:
        return self.cut_date


class CutCalendar:
    def __init__(self, cut_days: list[int], registration_offset_days: int,
                 approval_deadline_offset_days: int, tz: ZoneInfo) -> None:
        days = sorted(set(int(d) for d in cut_days))
        if not days or days[0] < 1 or days[-1] > 31:
            raise ValueError("Los días de corte deben estar entre 1 y 31.")
        if registration_offset_days < 0 or approval_deadline_offset_days < 0:
            raise ValueError("Los desplazamientos no pueden ser negativos.")
        self.cut_days = days
        self.registration_offset_days = registration_offset_days
        self.approval_deadline_offset_days = approval_deadline_offset_days
        self.tz = tz

    def cut_dates_in_month(self, year: int, month: int) -> list[date]:
        last = calendar.monthrange(year, month)[1]
        return sorted({date(year, month, min(d, last)) for d in self.cut_days})

    def _next_cut_on_or_after(self, day: date) -> date:
        year, month = day.year, day.month
        while True:
            for cut in self.cut_dates_in_month(year, month):
                if cut >= day:
                    return cut
            month += 1
            if month == 13:
                year, month = year + 1, 1

    def _previous_cut_before(self, day: date) -> date:
        year, month = day.year, day.month
        while True:
            for cut in reversed(self.cut_dates_in_month(year, month)):
                if cut < day:
                    return cut
            month -= 1
            if month == 0:
                year, month = year - 1, 12

    def _build(self, cut: date) -> CutPeriod:
        start = self._previous_cut_before(cut) + timedelta(days=1)
        reg_deadline = cut - timedelta(days=self.registration_offset_days)
        local_deadline = datetime.combine(
            cut + timedelta(days=self.approval_deadline_offset_days), time(23, 59, 59),
            tzinfo=self.tz)
        utc_deadline = local_deadline.astimezone(UTC).replace(tzinfo=None)
        return CutPeriod(period_start=start, cut_date=cut, registration_deadline=reg_deadline,
                         approval_deadline=utc_deadline, approval_deadline_local=local_deadline)

    def period_for(self, day: date) -> CutPeriod:
        return self._build(self._next_cut_on_or_after(day))

    def next_period(self, period: CutPeriod) -> CutPeriod:
        return self.period_for(period.cut_date + timedelta(days=1))

    def period_for_registration(self, session_date: date, today: date) -> CutPeriod:
        """Corte al que se asigna una clase registrada hoy (FR-024)."""
        period = self.period_for(session_date)
        while today > period.registration_deadline:
            period = self.next_period(period)
        return period
