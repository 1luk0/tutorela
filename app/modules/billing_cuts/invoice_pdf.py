"""Arma el documento de la cuenta de cobro, independiente del motor de PDF (FR-034)."""

from __future__ import annotations

from datetime import date

from app.modules.billing_cuts.models import TutorInvoice
from app.modules.sessions.schemas import SessionDTO
from app.shared.dates import format_date
from app.shared.interfaces import IPdfGenerator, PdfDocument, PdfTable
from app.shared.money import format_cop, format_hours


class InvoicePdfBuilder:
    def __init__(self, generator: IPdfGenerator) -> None:
        self._generator = generator

    def build(self, invoice: TutorInvoice, cut_date: date, sessions: list[SessionDTO],
              labels: dict[int, str]) -> bytes:
        rows = [[format_date(s.session_date), labels.get(s.package_id, f"#{s.package_id}"),
                 format_hours(s.duration_minutes), s.modality.label,
                 format_cop(s.fee_amount), format_cop(s.applied_transport),
                 format_cop(s.materials_amount), format_cop(s.total_amount)]
                for s in sorted(sessions, key=lambda x: (x.session_date, x.id))]
        document = PdfDocument(
            title="Cuenta de cobro",
            subtitle=f"No. {invoice.number}",
            header_lines=[("Fecha de corte", format_date(cut_date)),
                          ("Nombre del tutor", invoice.tutor_full_name),
                          ("Cédula", invoice.tutor_document_number),
                          ("Clases aprobadas", str(len(rows)))],
            tables=[PdfTable(headers=["Fecha", "Estudiante / paquete", "Duración", "Modalidad",
                                      "Honorarios", "Transporte", "Materiales", "Valor"],
                             rows=rows,
                             column_widths=[1.9, 5.2, 1.6, 1.8, 2.0, 1.9, 1.9, 2.0])],
            totals=[("Honorarios", format_cop(invoice.fees_subtotal)),
                    ("Auxilio de transporte", format_cop(invoice.transport_subtotal)),
                    ("Materiales didácticos", format_cop(invoice.materials_subtotal)),
                    ("Total a pagar", format_cop(invoice.total))],
            footer_lines=["Firma del tutor: ______________________________",
                          "Documento generado por Tutorela. El pago se realiza por transferencia "
                          "bancaria externa."])
        return self._generator.render(document)
