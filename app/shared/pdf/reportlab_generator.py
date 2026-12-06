"""Generador de PDF con ReportLab Platypus (research.md R-01)."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.shared.interfaces import IPdfGenerator, PdfDocument


class ReportLabPdfGenerator(IPdfGenerator):
    def render(self, document: PdfDocument) -> bytes:
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=LETTER, leftMargin=2 * cm, rightMargin=2 * cm,
                                topMargin=2 * cm, bottomMargin=2 * cm, title=document.title)
        styles = getSampleStyleSheet()
        story: list = []  # type: ignore[type-arg]
        story.append(Paragraph(escape(document.title), styles["Title"]))
        if document.subtitle:
            story.append(Paragraph(escape(document.subtitle), styles["Heading3"]))
        story.append(Spacer(1, 0.3 * cm))

        if document.header_lines:
            data = [[Paragraph(f"<b>{escape(k)}</b>", styles["Normal"]),
                     Paragraph(escape(v), styles["Normal"])] for k, v in document.header_lines]
            table = Table(data, colWidths=[5 * cm, 12 * cm])
            table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                       ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            story.extend([table, Spacer(1, 0.5 * cm)])

        for pdf_table in document.tables:
            data = [[Paragraph(f"<b>{escape(h)}</b>", styles["Normal"])
                     for h in pdf_table.headers]]
            data += [[Paragraph(escape(c), styles["Normal"]) for c in row]
                     for row in pdf_table.rows]
            widths = [w * cm for w in pdf_table.column_widths] if pdf_table.column_widths \
                else None
            table = Table(data, colWidths=widths, repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9eaff")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9ca3af")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f7fa")]),
            ]))
            story.extend([table, Spacer(1, 0.5 * cm)])

        if document.totals:
            data = [[Paragraph(f"<b>{escape(k)}</b>", styles["Normal"]),
                     Paragraph(f"<b>{escape(v)}</b>", styles["Normal"])]
                    for k, v in document.totals]
            table = Table(data, colWidths=[12 * cm, 5 * cm], hAlign="RIGHT")
            table.setStyle(TableStyle([("LINEABOVE", (0, -1), (-1, -1), 1, colors.black),
                                       ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
            story.extend([table, Spacer(1, 0.8 * cm)])

        for line in document.footer_lines:
            story.append(Paragraph(escape(line), styles["Normal"]))
            story.append(Spacer(1, 0.2 * cm))

        doc.build(story)
        return buffer.getvalue()
