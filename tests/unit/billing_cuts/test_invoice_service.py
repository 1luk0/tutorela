from datetime import date, datetime
from decimal import Decimal

import pytest

from app.core.exceptions import FileRejected, NotFound, PermissionDenied
from app.modules.notifications.models import NotificationType
from tests.fakes.world import World

PDF = b"%PDF-1.4 firmado"


@pytest.fixture
def w() -> World:
    return World(now=datetime(2026, 5, 10, 15), today=date(2026, 5, 10))


def test_generation_number_snapshot_and_pdf(w: World) -> None:
    ref = w.approved_invoice()
    inv = w.invoice_repo.items[ref.id]
    assert inv.number == "CC-2026-000001"
    assert inv.tutor_full_name == "Ana Tutor"
    assert inv.tutor_document_number == w.tutor_user.document_number
    assert inv.total == Decimal("123000.00")  # 78.000 + 45.000
    assert inv.generated_pdf_path in w.storage.files
    doc = w.pdf.rendered[-1]
    assert doc.subtitle == "No. CC-2026-000001" and len(doc.tables[0].rows) == 2
    assert w.notification_repo.of_type(NotificationType.INVOICE_GENERATED)


def test_sequential_numbers(w: World) -> None:
    w.approved_invoice()
    pkg = w.make_package(tutor_ids=[w.tutor2_user.id])
    r = w.register(pkg.id, actor=w.tutor2)
    w.check(r.session.id)
    ref = w.cuts.approve_tutor(w.accountant, r.cut_id, w.tutor2_user.id).invoice
    assert ref.number == "CC-2026-000002"


def test_only_owner_tutor_uploads(w: World) -> None:
    ref = w.approved_invoice()
    with pytest.raises(NotFound):
        w.invoices.upload_signed(w.tutor2, ref.id, PDF, "f.pdf")
    with pytest.raises(PermissionDenied):
        w.invoices.upload_signed(w.accountant, ref.id, PDF, "f.pdf")
    d = w.invoices.upload_signed(w.tutor, ref.id, PDF, "firmada.pdf")
    assert d.invoice.status == "FIRMADA_SUBIDA" and len(d.files) == 1


def test_upload_validation(w: World) -> None:
    ref = w.approved_invoice()
    with pytest.raises(FileRejected) as exc:
        w.invoices.upload_signed(w.tutor, ref.id, b"PK\x03\x04", "f.pdf")
    assert exc.value.status_code == 415
    with pytest.raises(FileRejected) as exc:
        w.invoices.upload_signed(w.tutor, ref.id, b"%PDF-" + b"0" * (5 * 1024 * 1024), "f.pdf")
    assert exc.value.status_code == 413


def test_reject_notifies_and_keeps_history(w: World) -> None:
    ref = w.approved_invoice()
    w.invoices.upload_signed(w.tutor, ref.id, PDF, "uno.pdf")
    w.invoices.reject(w.accountant, ref.id, "Falta la firma en la segunda hoja")
    note = w.notification_repo.of_type(NotificationType.INVOICE_REJECTED)[0]
    assert "Falta la firma" in note.message and note.recipient_id == w.tutor_user.id
    d = w.invoices.upload_signed(w.tutor, ref.id, PDF, "dos.pdf")
    assert len(d.files) == 2 and d.last_rejection == "Falta la firma en la segunda hoja"


def test_only_owner_marks_paid_and_settles_sessions(w: World) -> None:
    ref = w.approved_invoice()
    w.invoices.upload_signed(w.tutor, ref.id, PDF, "f.pdf")
    w.invoices.accept(w.accountant, ref.id)
    with pytest.raises(PermissionDenied):
        w.invoices.mark_paid(w.accountant, ref.id, date(2026, 5, 10))
    d = w.invoices.mark_paid(w.owner, ref.id, date(2026, 5, 10))
    assert d.invoice.status == "PAGADA"
    assert {s.status for s in w.sessions.sessions_for_invoice(ref.id)} == {"LIQUIDADA"}
    assert w.notification_repo.of_type(NotificationType.INVOICE_PAID)


def test_tutor_sees_only_own(w: World) -> None:
    ref = w.approved_invoice()
    assert [i.id for i in w.invoices.list(w.tutor)] == [ref.id]
    assert w.invoices.list(w.tutor2) == []
    with pytest.raises(NotFound):
        w.invoices.download_pdf(w.tutor2, ref.id)
    content, name = w.invoices.download_pdf(w.tutor, ref.id)
    assert name == "CC-2026-000001.pdf" and content


def test_expense_summary(w: World) -> None:
    ref = w.approved_invoice()
    s = w.invoices.expense_summary(date(2026, 5, 1), date(2026, 5, 31))
    assert s.paid == 0 and s.pending == Decimal("123000.00")
    w.invoices.upload_signed(w.tutor, ref.id, PDF, "f.pdf")
    w.invoices.accept(w.owner, ref.id)
    w.invoices.mark_paid(w.owner, ref.id, date(2026, 5, 10))
    s = w.invoices.expense_summary(date(2026, 5, 1), date(2026, 5, 31))
    assert s.paid == Decimal("123000.00") and s.pending_count == 0
