from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.core.exceptions import BusinessRuleViolation, InvalidStateTransition
from app.modules.billing_cuts.models import InvoiceStatus, TutorInvoice

NOW = datetime(2026, 5, 16, 15)
S = [SimpleNamespace(fee_amount=Decimal("60000"), applied_transport=Decimal("10000"),
                     materials_amount=Decimal("8000")),
     SimpleNamespace(fee_amount=Decimal("45000"), applied_transport=Decimal("0"),
                     materials_amount=Decimal("0"))]


def _inv() -> TutorInvoice:
    return TutorInvoice.generate(number="CC-2026-000001", cut_id=1, tutor_id=3,
                                 tutor_full_name="Ana", tutor_document_number="1020304050",
                                 sessions=S)


def test_totals_are_sum_of_subtotals() -> None:
    i = _inv()
    assert (i.fees_subtotal, i.transport_subtotal, i.materials_subtotal) == (
        Decimal("105000.00"), Decimal("10000.00"), Decimal("8000.00"))
    assert i.total == Decimal("123000.00") and i.status is InvoiceStatus.GENERADA


def test_full_lifecycle() -> None:
    i = _inv()
    i.upload_signed()
    i.reject("La firma no es legible en el documento")
    assert i.status is InvoiceStatus.RECHAZADA
    i.upload_signed()
    i.accept(2, NOW)
    assert i.status is InvoiceStatus.APROBADA_PAGO and i.approved_by == 2
    i.mark_paid(1, date(2026, 5, 16), today=date(2026, 5, 16), now=NOW)
    assert i.status is InvoiceStatus.PAGADA and i.disbursement_date == date(2026, 5, 16)


@pytest.mark.parametrize("reason", ["corta", "x" * 501, "   "])
def test_reject_reason_length(reason: str) -> None:
    i = _inv()
    i.upload_signed()
    with pytest.raises(BusinessRuleViolation) as exc:
        i.reject(reason)
    assert exc.value.code == "INVALID_REASON"


def test_invalid_transitions() -> None:
    i = _inv()
    with pytest.raises(InvalidStateTransition):
        i.accept(2, NOW)
    with pytest.raises(InvalidStateTransition):
        i.mark_paid(1, date(2026, 5, 16), today=date(2026, 5, 16), now=NOW)
    with pytest.raises(InvalidStateTransition):
        i.reject("Motivo suficientemente largo")


def test_mark_paid_future_date_rejected() -> None:
    i = _inv()
    i.upload_signed()
    i.accept(2, NOW)
    with pytest.raises(BusinessRuleViolation):
        i.mark_paid(1, date(2026, 5, 17), today=date(2026, 5, 16), now=NOW)


def test_requires_sessions() -> None:
    with pytest.raises(BusinessRuleViolation):
        TutorInvoice.generate(number="X", cut_id=1, tutor_id=1, tutor_full_name="A",
                              tutor_document_number="1", sessions=[])
