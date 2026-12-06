"""API de cortes y cuentas de cobro (/api/v1/cuts, /api/v1/invoices)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.security.rbac import Permission, Principal, get_principal, require
from app.modules.billing_cuts.models import InvoiceStatus
from app.modules.billing_cuts.schemas import (
    ApprovalResult,
    CutAudit,
    InvoiceDetail,
    InvoiceDTO,
    MarkInvoicePaid,
    PayCutDTO,
    RejectRequest,
)

router = APIRouter(prefix="/api/v1", tags=["billing_cuts"])


def invoice_reader(p: Principal = Depends(get_principal)) -> Principal:
    if not p.can(Permission.VIEW_ALL_INVOICES):
        p.require(Permission.VIEW_OWN_INVOICES)
    return p


def pdf_response(content: bytes, filename: str, inline: bool = False) -> Response:
    disposition = "inline" if inline else "attachment"
    return Response(content, media_type="application/pdf",
                    headers={"Content-Disposition": f'{disposition}; filename="{filename}"'})


# ---------------- cortes ----------------
@router.get("/cuts", response_model=list[PayCutDTO])
def list_cuts(year: int | None = None, p: Principal = Depends(require(Permission.VIEW_CUTS)),
              c: Container = Depends(get_container)) -> list[PayCutDTO]:
    return c.cuts.list_cuts(p, year)  # type: ignore[no-any-return]


@router.get("/cuts/current", response_model=PayCutDTO)
def current_cut(p: Principal = Depends(require(Permission.VIEW_CUTS)),
                c: Container = Depends(get_container)) -> PayCutDTO:
    return c.cuts.current(p)  # type: ignore[no-any-return]


@router.get("/cuts/{cut_id}/audit", response_model=CutAudit)
def cut_audit(cut_id: int, p: Principal = Depends(require(Permission.AUDIT_SESSIONS)),
              c: Container = Depends(get_container)) -> CutAudit:
    return c.cuts.audit_summary(p, cut_id)  # type: ignore[no-any-return]


@router.post("/cuts/{cut_id}/tutors/{tutor_id}/approve", response_model=ApprovalResult)
def approve_tutor(cut_id: int, tutor_id: int,
                  p: Principal = Depends(require(Permission.APPROVE_CUTS)),
                  c: Container = Depends(get_container)) -> ApprovalResult:
    return c.cuts.approve_tutor(p, cut_id, tutor_id)  # type: ignore[no-any-return]


# ---------------- cuentas de cobro ----------------
@router.get("/invoices", response_model=list[InvoiceDTO])
def list_invoices(status: InvoiceStatus | None = None, cut_id: int | None = None,
                  tutor_id: int | None = None, p: Principal = Depends(invoice_reader),
                  c: Container = Depends(get_container)) -> list[InvoiceDTO]:
    return c.invoices.list(p, status, cut_id, tutor_id)  # type: ignore[no-any-return]


@router.get("/invoices/{invoice_id}", response_model=InvoiceDetail)
def invoice_detail(invoice_id: int, p: Principal = Depends(invoice_reader),
                   c: Container = Depends(get_container)) -> InvoiceDetail:
    return c.invoices.get(p, invoice_id)  # type: ignore[no-any-return]


@router.get("/invoices/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, p: Principal = Depends(invoice_reader),
                c: Container = Depends(get_container)) -> Response:
    content, name = c.invoices.download_pdf(p, invoice_id)
    return pdf_response(content, name)


@router.post("/invoices/{invoice_id}/signed", response_model=InvoiceDetail)
async def upload_signed(invoice_id: int, file: UploadFile = File(...),
                        p: Principal = Depends(require(Permission.UPLOAD_SIGNED_INVOICE)),
                        c: Container = Depends(get_container)) -> InvoiceDetail:
    content = await file.read()
    return c.invoices.upload_signed(p, invoice_id, content,  # type: ignore[no-any-return]
                                    file.filename)


@router.get("/invoices/{invoice_id}/signed/{file_id}")
def signed_file(invoice_id: int, file_id: int, p: Principal = Depends(invoice_reader),
                c: Container = Depends(get_container)) -> Response:
    content, name = c.invoices.download_signed(p, invoice_id, file_id)
    return pdf_response(content, name)


@router.post("/invoices/{invoice_id}/reject", response_model=InvoiceDetail)
def reject(invoice_id: int, data: RejectRequest,
           p: Principal = Depends(require(Permission.REVIEW_INVOICES)),
           c: Container = Depends(get_container)) -> InvoiceDetail:
    return c.invoices.reject(p, invoice_id, data.reason)  # type: ignore[no-any-return]


@router.post("/invoices/{invoice_id}/accept", response_model=InvoiceDetail)
def accept(invoice_id: int, p: Principal = Depends(require(Permission.REVIEW_INVOICES)),
           c: Container = Depends(get_container)) -> InvoiceDetail:
    return c.invoices.accept(p, invoice_id)  # type: ignore[no-any-return]


@router.post("/invoices/{invoice_id}/mark-paid", response_model=InvoiceDetail)
def mark_paid(invoice_id: int, data: MarkInvoicePaid,
              p: Principal = Depends(require(Permission.MARK_INVOICE_PAID)),
              c: Container = Depends(get_container)) -> InvoiceDetail:
    return c.invoices.mark_paid(p, invoice_id, data.disbursement_date)  # type: ignore[no-any-return]
