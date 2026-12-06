from datetime import date, datetime
from decimal import Decimal

import pytest

from app.core.exceptions import PermissionDenied
from tests.fakes.world import World


@pytest.fixture
def w() -> World:
    return World(now=datetime(2026, 5, 10, 15), today=date(2026, 5, 10))


def _period(w: World, **kw):  # type: ignore[no-untyped-def]
    return w.dashboard.resolve_period(today=w.clock.today(), **kw)


def test_period_resolution(w: World) -> None:
    p = _period(w)
    assert (p.start, p.end, p.label) == (date(2026, 5, 1), date(2026, 5, 31), "Mayo 2026")
    p = _period(w, month="2026-02")
    assert p.end == date(2026, 2, 28)
    cut = w.cut_calendar.current()
    p = _period(w, cut_id=cut.id)
    assert (p.start, p.end) == (cut.period_start, cut.period_end)
    p = _period(w, start=date(2026, 5, 3), end=date(2026, 5, 9))
    assert p.start == date(2026, 5, 3)


def test_summary_totals(w: World) -> None:
    ref = w.approved_invoice()  # paquete de 10 h individual = 600.000, dos clases 3,5 h
    pkg2 = w.make_package(minutes=60, group=True)  # 45.000
    w.packages.mark_paid(w.owner, pkg2.id, date(2026, 5, 9))
    w.register(pkg2.id, duration=120)  # deja el paquete en −1 h → alerta
    s = w.dashboard.summary(w.owner, _period(w))
    assert s.income_packages_pending == Decimal("600000.00")
    assert s.income_packages_paid == Decimal("45000.00")
    assert s.packages_sold == 2
    assert s.expenses_pending == Decimal("123000.00") and s.expenses_paid == 0
    assert [a.package_id for a in s.alerts] == [pkg2.id]
    assert s.total_minutes == 120 + 90 + 120
    assert s.approved_minutes == 210 and s.pending_minutes == 120
    assert s.hours_by_tutor[0].tutor_name == "Ana Tutor"
    w.invoices.upload_signed(w.tutor, ref.id, b"%PDF-1.4", "f.pdf")
    w.invoices.accept(w.owner, ref.id)
    w.invoices.mark_paid(w.owner, ref.id, date(2026, 5, 10))
    s = w.dashboard.summary(w.owner, _period(w))
    assert s.expenses_paid == Decimal("123000.00") and s.expenses_pending == 0


def test_extra_charge_income(w: World) -> None:
    from app.modules.clients_packages.models import SettlementMethod
    from app.modules.clients_packages.schemas import SettleDebtRequest
    pkg = w.make_package(minutes=60)
    w.packages.consume(pkg.id, 120)
    w.packages.settle_debt(w.owner, pkg.id, SettleDebtRequest(
        method=SettlementMethod.EXTRA_CHARGE, minutes=60))
    s = w.dashboard.summary(w.owner, _period(w))
    assert s.income_extra_pending == Decimal("40000.00")
    assert s.income_pending == Decimal("100000.00")


def test_only_owner(w: World) -> None:
    with pytest.raises(PermissionDenied):
        w.dashboard.summary(w.accountant, _period(w))
    with pytest.raises(PermissionDenied):
        w.dashboard.summary(w.tutor, _period(w))


def test_annual_summary_and_balance(w: World) -> None:
    from app.core.exceptions import BusinessRuleViolation

    w.approved_invoice()  # paquete 10 h = 600.000 pendiente; cuenta 123.000 por pagar
    pkg2 = w.make_package(minutes=60, group=True)  # 45.000 pagado
    w.packages.mark_paid(w.owner, pkg2.id, date(2026, 5, 9))
    w.register(pkg2.id, duration=120)  # deuda: no cuenta como prepagado
    a = w.dashboard.annual(w.owner, 2026, w.clock.today())

    may = a.months[4]
    assert (may.label, may.is_future) == ("May", False)
    assert may.income_paid == Decimal("45000.00") and may.income_pending == Decimal("600000.00")
    assert may.expenses_pending == Decimal("123000.00") and may.expenses_paid == 0
    assert (may.minutes, may.sessions, may.packages_sold) == (330, 3, 2)
    assert all(m.is_future for m in a.months[5:]) and a.months[0].income_paid == 0
    assert a.totals.income_paid == Decimal("45000.00") and a.totals.minutes == 330

    b = a.balance
    assert b.cash_result == Decimal("45000.00")
    assert (b.receivable, b.payable) == (Decimal("600000.00"), Decimal("123000.00"))
    assert b.projected_result == Decimal("522000.00")
    # 600 − 210 min dictados = 390 min a 60.000/h
    assert (b.prepaid_minutes, b.prepaid_value, b.prepaid_packages) == (
        390, Decimal("390000.00"), 1)
    assert a.years[0] == 2026 and 2022 in a.years

    with pytest.raises(PermissionDenied):
        w.dashboard.annual(w.accountant, 2026, w.clock.today())
    with pytest.raises(BusinessRuleViolation):
        w.dashboard.annual(w.owner, 1990, w.clock.today())


def test_annual_chart_geometry(w: World) -> None:
    from app.modules.dashboard.chart import EXPENSE_COLOR, INCOME_COLOR, build_annual_chart

    w.approved_invoice()
    pkg = w.make_package(minutes=60)
    w.packages.mark_paid(w.owner, pkg.id, date(2026, 5, 9))
    chart = build_annual_chart(w.dashboard.annual(w.owner, 2026, w.clock.today()).months)
    assert not chart.empty and len(chart.groups) == 12
    may = chart.groups[4]
    assert [b.color for b in may.bars] == [INCOME_COLOR]
    assert "Ingresos cobrados $60.000" in may.title
    assert chart.groups[11].is_future and chart.groups[11].bars == []
    assert chart.ticks[0].label == "$0" and chart.ticks[-1].y >= 0
    assert EXPENSE_COLOR != INCOME_COLOR
    empty = build_annual_chart(w.dashboard.annual(w.owner, 2025, w.clock.today()).months)
    assert empty.empty and empty.ticks == []


def test_current_state_money_and_operation(w: World) -> None:
    from app.modules.settings.models import SettingKey

    w.approved_invoice()  # paquete 600.000 por cobrar; cuenta 123.000 por pagar
    pkg2 = w.make_package(minutes=60, group=True)  # 45.000
    w.packages.mark_paid(w.owner, pkg2.id, date(2026, 5, 9))
    pending = w.register(pkg2.id, duration=120).session  # por auditar → sin liquidar
    st = w.dashboard.current_state(w.owner, w.clock.today())

    assert (st.opening_cash, st.opening_date) == (Decimal("0.00"), date(2026, 1, 1))
    assert st.collected_since == Decimal("45000.00") and st.paid_since == 0
    assert st.cash_available == Decimal("45000.00")
    assert (st.receivable, st.payable) == (Decimal("600000.00"), Decimal("123000.00"))
    assert (st.unbilled, st.unbilled_count) == (pending.total_amount, 1)
    assert st.net_position == Decimal("45000.00") + Decimal("600000.00") - Decimal(
        "123000.00") - pending.total_amount
    assert (st.debt_packages, st.debt_minutes) == (1, 60)
    assert (st.active_tutors, st.active_clients, st.pending_audit) == (2, 2, 1)

    # La Dueña registra el saldo real del banco hoy: solo cuentan movimientos desde hoy.
    w.settings.change(w.owner, SettingKey.OPENING_CASH, "2000000", reason="Extracto bancario")
    st = w.dashboard.current_state(w.owner, w.clock.today())
    assert st.opening_date == date(2026, 5, 10) and st.collected_since == 0
    assert st.cash_available == Decimal("2000000.00")

    with pytest.raises(PermissionDenied):
        w.dashboard.current_state(w.accountant, w.clock.today())
