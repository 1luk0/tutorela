"""Páginas de auditoría del corte (US4) y cuentas de cobro (US6)."""

from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.exceptions import DomainError
from app.core.security.rbac import Permission, Principal, require
from app.core.web import hx_redirect, redirect, render
from app.modules.billing_cuts.models import InvoiceStatus
from app.modules.billing_cuts.router import invoice_reader, pdf_response
from app.modules.sessions.schemas import ChecksUpdate
from app.shared.money import format_cop

router = APIRouter(include_in_schema=False)
AUDIT = require(Permission.AUDIT_SESSIONS)
REVIEW = require(Permission.REVIEW_INVOICES)
OWN_INVOICES = require(Permission.VIEW_OWN_INVOICES)


# ======================= auditoría =======================
@router.get("/auditoria")
def audit_home(request: Request, p: Principal = Depends(AUDIT),
               c: Container = Depends(get_container)) -> Response:
    c.cuts.ensure_cuts()
    cuts = c.cuts.list_cuts(p)
    open_cuts = [cut for cut in cuts if cut.status == "OPEN"]
    return render(request, "cuts/index.html",
                  {"open_cuts": open_cuts, "cuts": cuts,
                   "pending_review": c.invoices.pending_review_count()})


def _audit_ctx(p: Principal, c: Container, cut_id: int, tutor_id: int | None) -> dict[str, Any]:
    audit = c.cuts.audit_summary(p, cut_id)
    selected = tutor_id or (audit.tutors[0].tutor_id if audit.tutors else None)
    sessions = c.sessions.list_for_cut(cut_id, selected) if selected else []
    views = c.sessions.views_for(p, sessions)
    return {"audit": audit, "selected": selected, "rows": views}


@router.get("/auditoria/cortes/{cut_id}")
def audit_cut(request: Request, cut_id: int, tutor: int | None = None,
              p: Principal = Depends(AUDIT), c: Container = Depends(get_container)) -> Response:
    return render(request, "cuts/audit.html", _audit_ctx(p, c, cut_id, tutor))


@router.post("/auditoria/clases/{session_id}/checks")
def toggle_checks(request: Request, session_id: int, planning: str = Form(""),
                  feedback: str = Form(""), p: Principal = Depends(AUDIT),
                  c: Container = Depends(get_container)) -> Response:
    """HTMX: guarda los checks y devuelve la fila actualizada sin recargar."""
    s = c.sessions.set_checks(p, session_id, ChecksUpdate(planning_verified=planning == "1",
                                                          feedback_verified=feedback == "1"))
    view = c.sessions.views_for(p, [s])[0]
    return render(request, "cuts/_session_row.html", {"v": view, "approval_open": True})


@router.post("/auditoria/cortes/{cut_id}/tutores/{tutor_id}/aprobar")
def approve(cut_id: int, tutor_id: int, p: Principal = Depends(require(Permission.APPROVE_CUTS)),
            c: Container = Depends(get_container)) -> Response:
    target = f"/auditoria/cortes/{cut_id}?tutor={tutor_id}"
    try:
        result = c.cuts.approve_tutor(p, cut_id, tutor_id)
    except DomainError as exc:
        return redirect(target, exc.message, "error")
    msg = f"Corte aprobado: {result.approved_sessions} clase(s) aprobada(s), " \
          f"{result.deferred_sessions} aplazada(s) al corte siguiente."
    if result.invoice:
        msg += f" Cuenta de cobro {result.invoice.number} por {format_cop(result.invoice.total)}."
    return redirect(target, msg)


# ======================= cuentas de cobro: tutor =======================
@router.get("/tutor/cuentas")
def tutor_invoices(request: Request, p: Principal = Depends(OWN_INVOICES),
                   c: Container = Depends(get_container)) -> Response:
    details = c.invoices.details(p)
    return render(request, "invoices/tutor_list.html", {"details": details})


@router.post("/tutor/cuentas/{invoice_id}/firmada")
async def upload_signed(request: Request, invoice_id: int,
                        p: Principal = Depends(require(Permission.UPLOAD_SIGNED_INVOICE)),
                        c: Container = Depends(get_container)) -> Response:
    form = await request.form()
    file = form.get("file")
    if not isinstance(file, UploadFile) or not file.filename:
        return hx_redirect("/tutor/cuentas", "Selecciona el PDF firmado.", "error")
    try:
        detail = c.invoices.upload_signed(p, invoice_id, await file.read(), file.filename)
    except DomainError as exc:
        return hx_redirect("/tutor/cuentas", exc.message, "error")
    return hx_redirect("/tutor/cuentas",
                       f"Cuenta de cobro {detail.invoice.number} firmada enviada a revisión.")


@router.get("/cuentas/{invoice_id}/pdf")
def invoice_pdf(invoice_id: int, p: Principal = Depends(invoice_reader),
                c: Container = Depends(get_container)) -> Response:
    content, name = c.invoices.download_pdf(p, invoice_id)
    return pdf_response(content, name, inline=True)


@router.get("/cuentas/{invoice_id}/firmada/{file_id}")
def signed_pdf(invoice_id: int, file_id: int, p: Principal = Depends(invoice_reader),
               c: Container = Depends(get_container)) -> Response:
    content, name = c.invoices.download_signed(p, invoice_id, file_id)
    return pdf_response(content, name, inline=True)


# ======================= cuentas de cobro: administración =======================
@router.get("/cuentas")
def admin_invoices(request: Request, estado: str | None = None,
                   p: Principal = Depends(require(Permission.VIEW_ALL_INVOICES)),
                   c: Container = Depends(get_container)) -> Response:
    status = InvoiceStatus(estado) if estado and estado in InvoiceStatus.__members__ else None
    if estado is None:
        status = InvoiceStatus.FIRMADA_SUBIDA
    invoices = c.invoices.list(p, status)
    return render(request, "invoices/admin_list.html",
                  {"invoices": invoices, "status": status.value if status else "",
                   "statuses": list(InvoiceStatus)})


@router.get("/cuentas/{invoice_id}")
def review_page(request: Request, invoice_id: int, p: Principal = Depends(REVIEW),
                c: Container = Depends(get_container)) -> Response:
    detail = c.invoices.get(p, invoice_id)
    sessions = c.sessions.sessions_for_invoice(invoice_id)
    labels = c.sessions.package_labels([s.package_id for s in sessions])
    return render(request, "invoices/review.html",
                  {"d": detail, "sessions": sessions, "labels": labels,
                   "today": c.clock.today()})


@router.post("/cuentas/{invoice_id}/rechazar")
def reject(invoice_id: int, reason: str = Form(""), p: Principal = Depends(REVIEW),
           c: Container = Depends(get_container)) -> Response:
    try:
        c.invoices.reject(p, invoice_id, reason)
    except DomainError as exc:
        return redirect(f"/cuentas/{invoice_id}", exc.message, "error")
    return redirect("/cuentas", "Cuenta de cobro rechazada; se notificó al tutor.")


@router.post("/cuentas/{invoice_id}/aceptar")
def accept(invoice_id: int, p: Principal = Depends(REVIEW),
           c: Container = Depends(get_container)) -> Response:
    try:
        c.invoices.accept(p, invoice_id)
    except DomainError as exc:
        return redirect(f"/cuentas/{invoice_id}", exc.message, "error")
    return redirect(f"/cuentas/{invoice_id}", "Cuenta de cobro aprobada para pago.")


@router.post("/cuentas/{invoice_id}/pagar")
def mark_paid(invoice_id: int, disbursement_date: str = Form(""),
              p: Principal = Depends(require(Permission.MARK_INVOICE_PAID)),
              c: Container = Depends(get_container)) -> Response:
    try:
        c.invoices.mark_paid(p, invoice_id, date.fromisoformat(disbursement_date))
    except ValueError:
        return redirect(f"/cuentas/{invoice_id}", "Indica la fecha de desembolso.", "error")
    except DomainError as exc:
        return redirect(f"/cuentas/{invoice_id}", exc.message, "error")
    return redirect(f"/cuentas/{invoice_id}", "Cuenta de cobro marcada como pagada; las clases "
                                              "quedaron liquidadas.")
