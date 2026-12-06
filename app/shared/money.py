"""Utilidades de dinero (Decimal) y formato COP (research.md R-08)."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def to_money(value: Decimal | int | float | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


_THOUSANDS = re.compile(r"^\d{1,3}(\.\d{3})+$")


def parse_money(text: str) -> Decimal:
    """Interpreta montos escritos en formato colombiano o técnico.

    "32.000" → 32000; "32.000,50" → 32000.50; "32000.5" → 32000.50; "$ 1.200.000" → 1200000.
    Lanza ValueError si el texto no es un número.
    """
    raw = str(text).replace("$", "").replace(" ", "").strip()
    if not raw:
        raise ValueError("vacío")
    if "," in raw:
        raw = raw.replace(".", "").replace(",", ".")
    elif _THOUSANDS.match(raw.lstrip("-")):
        raw = raw.replace(".", "")
    try:
        return to_money(raw)
    except InvalidOperation as exc:
        raise ValueError("no numérico") from exc


def hours_from_minutes(minutes: int) -> Decimal:
    return Decimal(minutes) / Decimal(60)


def format_cop(value: Decimal | int | float | str | None) -> str:
    """$78.000 (sin decimales, separador de miles con punto)."""
    if value is None:
        return "—"
    amount = Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    sign = "-" if amount < 0 else ""
    return f"{sign}${abs(int(amount)):,}".replace(",", ".")


def format_hours(minutes: int | None) -> str:
    """150 → '2 h 30 min'; -60 → '-1 h'."""
    if minutes is None:
        return "—"
    sign = "-" if minutes < 0 else ""
    m = abs(minutes)
    h, rest = divmod(m, 60)
    if h and rest:
        return f"{sign}{h} h {rest} min"
    if h:
        return f"{sign}{h} h"
    return f"{sign}{rest} min"
