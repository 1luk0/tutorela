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
