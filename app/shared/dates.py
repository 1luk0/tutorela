"""Fechas: formato DD/MM/AAAA, zona America/Bogota y reloj inyectable."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

BOGOTA = ZoneInfo("America/Bogota")


def format_date(value: date | datetime | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        value = to_local(value)
    return value.strftime("%d/%m/%Y")


def format_datetime(value: datetime | None, tz: ZoneInfo = BOGOTA) -> str:
    if value is None:
        return "—"
    return to_local(value, tz).strftime("%d/%m/%Y %H:%M")


def to_local(value: datetime, tz: ZoneInfo = BOGOTA) -> datetime:
    """Convierte un datetime UTC (con o sin zona) a la zona local."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(tz)


class Clock:
    """Reloj del sistema. Se reemplaza por FakeClock en pruebas."""

    def __init__(self, tz: ZoneInfo = BOGOTA) -> None:
        self.tz = tz

    def now_utc(self) -> datetime:
        """UTC sin zona, como se guarda en BD."""
        return datetime.now(UTC).replace(tzinfo=None)

    def today(self) -> date:
        """Fecha local de negocio (America/Bogota)."""
        return datetime.now(self.tz).date()
