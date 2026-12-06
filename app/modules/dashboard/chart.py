"""Geometría de la gráfica anual (barras agrupadas ingresos vs egresos) para SVG en el servidor.

Sin JavaScript (CSP `script-src 'self'`): el detalle por mes se muestra con `<title>` nativo
sobre un área de mes completo (objetivo de hover mayor que la barra) y la tabla debajo es la
vista accesible de los mismos datos.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal

from app.modules.dashboard.schemas import MonthRow
from app.shared.money import format_cop

# Paleta categórica validada (slots 1 y 2) y tintas de la guía de visualización.
INCOME_COLOR = "#257de0"
EXPENSE_COLOR = "#f47230"
GRID_COLOR = "#e7e7e7"
AXIS_COLOR = "#c2c2c2"
TEXT_COLOR = "#666666"

WIDTH, HEIGHT = 720, 260
LEFT, RIGHT, TOP, BOTTOM = 64, 8, 12, 26
BAR_W, BAR_GAP, RADIUS = 16, 2, 4


@dataclass(frozen=True)
class Bar:
    path: str
    color: str


@dataclass(frozen=True)
class MonthGroup:
    x: float
    width: float
    label_x: float
    label: str
    title: str
    bars: list[Bar]
    is_future: bool


@dataclass(frozen=True)
class Tick:
    y: float
    label: str


@dataclass(frozen=True)
class AnnualChart:
    width: int
    height: int
    left: int
    right_x: int
    baseline_y: float
    groups: list[MonthGroup]
    ticks: list[Tick]
    empty: bool


def _nice_step(max_value: float, target_ticks: int = 4) -> float:
    raw = max_value / target_ticks
    magnitude = float(10 ** math.floor(math.log10(raw)))
    for factor in (1, 2, 2.5, 5, 10):
        if raw <= factor * magnitude:
            return factor * magnitude
    return 10 * magnitude


def _compact_cop(value: float) -> str:
    if value >= 1_000_000:
        text = f"{value / 1_000_000:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"${text} M"
    if value >= 1_000:
        return f"${value / 1_000:.0f} mil"
    return f"${value:.0f}"


def _bar_path(x: float, y: float, w: float, h: float) -> str:
    """Barra con extremo de datos redondeado (4 px) y base recta sobre la línea base."""
    r = min(RADIUS, h, w / 2)
    bottom = y + h
    return (f"M{x:.1f},{bottom:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} "
            f"H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{bottom:.1f} Z")


def build_annual_chart(months: list[MonthRow]) -> AnnualChart:
    plot_w = WIDTH - LEFT - RIGHT
    plot_h = HEIGHT - TOP - BOTTOM
    baseline = TOP + plot_h
    peak = max([float(m.income_paid) for m in months] + [float(m.expenses_paid) for m in months]
               + [0.0])
    empty = peak <= 0
    step = _nice_step(peak) if not empty else 1.0
    top_value = step * math.ceil(peak / step) if not empty else 1.0

    def y_of(value: Decimal) -> tuple[float, float]:
        h = float(value) / top_value * plot_h
        return baseline - h, h

    group_w = plot_w / len(months)
    pair_w = BAR_W * 2 + BAR_GAP
    groups: list[MonthGroup] = []
    for i, m in enumerate(months):
        gx = LEFT + i * group_w
        bx = gx + (group_w - pair_w) / 2
        bars: list[Bar] = []
        for offset, value, color in ((0, m.income_paid, INCOME_COLOR),
                                     (BAR_W + BAR_GAP, m.expenses_paid, EXPENSE_COLOR)):
            if value > 0:
                y, h = y_of(value)
                bars.append(Bar(path=_bar_path(bx + offset, y, BAR_W, max(h, 1.0)),
                                color=color))
        title = (f"{m.label}: sin datos (mes futuro)" if m.is_future else
                 f"{m.label} · Ingresos cobrados {format_cop(m.income_paid)} · "
                 f"Egresos pagados {format_cop(m.expenses_paid)} · "
                 f"Utilidad {format_cop(m.net)}")
        groups.append(MonthGroup(x=gx, width=group_w, label_x=gx + group_w / 2, label=m.label,
                                 title=title, bars=bars, is_future=m.is_future))

    ticks = []
    if not empty:
        tick = 0.0
        while tick <= top_value + 1e-6:
            ticks.append(Tick(y=baseline - tick / top_value * plot_h, label=_compact_cop(tick)))
            tick += step
    return AnnualChart(width=WIDTH, height=HEIGHT, left=LEFT, right_x=WIDTH - RIGHT,
                       baseline_y=baseline, groups=groups, ticks=ticks, empty=empty)
