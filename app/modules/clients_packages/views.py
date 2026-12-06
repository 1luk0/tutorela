"""Páginas de clientes, estudiantes (Ley 1581/1098) y paquetes de horas."""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import ValidationError

from app.core.container import Container, get_container
from app.core.exceptions import BusinessRuleViolation, DomainError
from app.core.security.rbac import Permission, Principal, require
from app.core.web import form_errors, hx_redirect, redirect, render
from app.modules.clients_packages.models import (
    ADULT_AGE,
    DocumentType,
    PackageType,
    SettlementMethod,
    age_on,
)
from app.modules.clients_packages.router import CONTENT_TYPES
from app.modules.clients_packages.schemas import (
    ClientCreate,
    GuardianCreate,
    PackageCreate,
    SettleDebtRequest,
    StudentCreate,
)
from app.shared.money import format_cop

router = APIRouter(include_in_schema=False)
VIEW_CLIENTS = require(Permission.VIEW_CLIENTS)
MANAGE_CLIENTS = require(Permission.MANAGE_CLIENTS)
VIEW_PACKAGES = require(Permission.VIEW_PACKAGES)
MANAGE_PACKAGES = require(Permission.MANAGE_PACKAGES)


def minutes_from_hours(text: str) -> int:
    try:
        value = Decimal((text or "").strip().replace(",", "."))
    except InvalidOperation:
        raise BusinessRuleViolation("Escribe las horas como número, p. ej. 10 o 7,5.",
                                    code="INVALID_HOURS",
                                    fields={"hours": "Número inválido."}) from None
    minutes = value * 60
    if minutes <= 0 or minutes != minutes.to_integral_value() or int(minutes) % 15:
        raise BusinessRuleViolation("Las horas deben ser positivas y en fracciones de 15 "
                                    "minutos (0,25 h).", code="INVALID_HOURS",
                                    fields={"hours": "Valor inválido."})
    return int(minutes)


def _ids(values: list[Any]) -> list[int]:
    return [int(v) for v in values if str(v).isdigit()]


def _is_minor(birth_date: str | None, today: date) -> bool:
    try:
        return age_on(date.fromisoformat(birth_date or ""), today) < ADULT_AGE
    except ValueError:
        return False


# ======================= clientes =======================
@router.get("/clientes")
def clients_page(request: Request, q: str | None = None, p: Principal = Depends(VIEW_CLIENTS),
                 c: Container = Depends(get_container)) -> Response:
    return render(request, "clients/list.html",
                  {"clients": c.clients.list(p, q), "q": q or "", "form": {}})


@router.post("/clientes")
def create_client(request: Request, full_name: str = Form(""), document_number: str = Form(""),
                  phone: str = Form(""), email: str = Form(""), notes: str = Form(""),
                  p: Principal = Depends(MANAGE_CLIENTS),
                  c: Container = Depends(get_container)) -> Response:
    form = {"full_name": full_name, "document_number": document_number, "phone": phone,
            "email": email, "notes": notes}
    try:
        client = c.clients.create(p, ClientCreate(**form))
    except (DomainError, ValidationError) as exc:
        return render(request, "clients/list.html",
                      {"clients": c.clients.list(p), "q": "", "form": form, "open_form": True,
                       **form_errors(exc)}, status_code=400)
    return redirect(f"/clientes/{client.id}", f"Cliente {client.full_name} creado.")


def _detail_context(p: Principal, c: Container, client_id: int) -> dict[str, Any]:
    client = c.clients.get(p, client_id)
    guardians = c.clients.guardians(p, client_id)
    students = c.students.list_for_client(p, client_id)
    packages = c.packages.list(p, client_id=client_id)
    names = {s.id: s.full_name for s in students}
    tutors = {u.id: u.full_name for u in c.users.list(p)}
    return {"client": client, "guardians": guardians, "students": students,
            "guardian_names": {g.id: g.full_name for g in guardians},
            "packages": packages, "student_names": names, "tutor_names": tutors,
            "document_types": list(DocumentType), "form": {}, "guardian_form": {}}


@router.get("/clientes/{client_id}")
def client_detail(request: Request, client_id: int, p: Principal = Depends(VIEW_CLIENTS),
                  c: Container = Depends(get_container)) -> Response:
    return render(request, "clients/detail.html", _detail_context(p, c, client_id))


@router.post("/clientes/{client_id}")
def update_client(request: Request, client_id: int, full_name: str = Form(""),
                  document_number: str = Form(""), phone: str = Form(""), email: str = Form(""),
                  notes: str = Form(""), p: Principal = Depends(MANAGE_CLIENTS),
                  c: Container = Depends(get_container)) -> Response:
    form = {"full_name": full_name, "document_number": document_number, "phone": phone,
            "email": email, "notes": notes}
    try:
        c.clients.update(p, client_id, ClientCreate(**form))
    except (DomainError, ValidationError) as exc:
        ctx = _detail_context(p, c, client_id)
        return render(request, "clients/detail.html",
                      {**ctx, "form": form, "edit_open": True, **form_errors(exc)},
                      status_code=400)
    return redirect(f"/clientes/{client_id}", "Cliente actualizado.")


@router.post("/clientes/{client_id}/acudientes")
def add_guardian(request: Request, client_id: int, full_name: str = Form(""),
                 document_type: str = Form("CC"), document_number: str = Form(""),
                 relationship: str = Form(""), phone: str = Form(""), email: str = Form(""),
                 p: Principal = Depends(MANAGE_CLIENTS),
                 c: Container = Depends(get_container)) -> Response:
    form = {"full_name": full_name, "document_type": document_type,
            "document_number": document_number, "relationship": relationship,
            "phone": phone, "email": email}
    try:
        g = c.clients.add_guardian(p, client_id, GuardianCreate(**form))
    except (DomainError, ValidationError) as exc:
        ctx = _detail_context(p, c, client_id)
        errors = form_errors(exc)
        return render(request, "clients/detail.html",
                      {**ctx, "guardian_form": form, "guardian_open": True,
                       "guardian_error": errors["error"],
                       "guardian_field_errors": errors["field_errors"]}, status_code=400)
    return redirect(f"/clientes/{client_id}", f"Acudiente {g.full_name} registrado.")


# ======================= estudiantes =======================
def _student_ctx(p: Principal, c: Container, client_id: int, form: dict[str, Any],
                 student: Any = None) -> dict[str, Any]:
    today = c.clock.today()
    return {"client": c.clients.get(p, client_id), "form": form, "student": student,
            "guardians": c.clients.guardians(p, client_id), "today": today,
            "show_guardian": _is_minor(str(form.get("birth_date") or ""), today)
            or bool(form.get("guardian_id")),
            "document_types": list(DocumentType), "guardian_form": form.get("guardian") or {}}


@router.get("/clientes/{client_id}/estudiantes/nuevo")
def new_student_page(request: Request, client_id: int, p: Principal = Depends(MANAGE_CLIENTS),
                     c: Container = Depends(get_container)) -> Response:
    return render(request, "clients/student_form.html",
                  _student_ctx(p, c, client_id, {"consent_date": c.clock.today().isoformat()}))


@router.get("/clientes/{client_id}/estudiantes/acudiente")
def guardian_fields(request: Request, client_id: int, birth_date: str = "",
                    p: Principal = Depends(MANAGE_CLIENTS),
                    c: Container = Depends(get_container)) -> Response:
    """Fragmento HTMX: aparece la sección de acudiente si la fecha indica que es menor."""
    ctx = _student_ctx(p, c, client_id, {"birth_date": birth_date})
    if not ctx["show_guardian"]:
        return HTMLResponse('<p class="text-sm text-gray-500">Estudiante mayor de edad: el '
                            'acudiente es opcional.</p>' + _optional_guardian(ctx))
    return render(request, "clients/_guardian_fields.html", {**ctx, "required": True})


def _optional_guardian(ctx: dict[str, Any]) -> str:
    if not ctx["guardians"]:
        return ""
    options = "".join(f'<option value="{g.id}">{_esc(g.full_name)}</option>'
                      for g in ctx["guardians"])
    return ('<label class="mt-2 block text-sm font-medium" for="f-guardian_id">Acudiente '
            '(opcional)</label><select id="f-guardian_id" name="guardian_id" class="input">'
            f'<option value="">Sin acudiente</option>{options}</select>')


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace(
        '"', "&quot;")


async def _student_form(request: Request) -> tuple[dict[str, Any], dict[str, Any] | None]:
    raw = await request.form()
    form = {k: str(raw.get(k) or "") for k in ("full_name", "birth_date", "consent_date",
                                               "guardian_id")}
    guardian = None
    if form["guardian_id"] == "new":
        guardian = {k: str(raw.get(f"g_{k}") or "") for k in
                    ("full_name", "document_type", "document_number", "relationship", "phone",
                     "email")}
        form["guardian"] = guardian  # type: ignore[assignment]
    return form, guardian


@router.post("/clientes/{client_id}/estudiantes/nuevo")
async def create_student(request: Request, client_id: int,
                         p: Principal = Depends(MANAGE_CLIENTS),
                         c: Container = Depends(get_container)) -> Response:
    form, guardian = await _student_form(request)
    try:
        guardian_id = form["guardian_id"] or None
        if guardian is not None:
            g = c.clients.add_guardian(p, client_id, GuardianCreate(**guardian))
            guardian_id = str(g.id)
        student = c.students.create(p, client_id, StudentCreate(
            full_name=form["full_name"], birth_date=form["birth_date"],
            consent_date=form["consent_date"] or None,
            guardian_id=guardian_id))
    except (DomainError, ValidationError) as exc:
        c.session.rollback()
        return render(request, "clients/student_form.html",
                      {**_student_ctx(p, c, client_id, form), **form_errors(exc)},
                      status_code=400)
    return redirect(f"/clientes/{client_id}", f"Estudiante {student.full_name} registrado.")


@router.get("/estudiantes/{student_id}/editar")
def edit_student_page(request: Request, student_id: int,
                      p: Principal = Depends(MANAGE_CLIENTS),
                      c: Container = Depends(get_container)) -> Response:
    student = c.students.get(p, student_id)
    form = {"full_name": student.full_name, "birth_date": student.birth_date.isoformat(),
            "consent_date": student.consent_date.isoformat(),
            "guardian_id": str(student.guardian_id or "")}
    return render(request, "clients/student_form.html",
                  _student_ctx(p, c, student.client_id, form, student))


@router.post("/estudiantes/{student_id}/editar")
async def update_student(request: Request, student_id: int,
                         p: Principal = Depends(MANAGE_CLIENTS),
                         c: Container = Depends(get_container)) -> Response:
    student = c.students.get(p, student_id)
    form, guardian = await _student_form(request)
    try:
        guardian_id = form["guardian_id"] or None
        if guardian is not None:
            g = c.clients.add_guardian(p, student.client_id, GuardianCreate(**guardian))
            guardian_id = str(g.id)
        c.students.update(p, student_id, StudentCreate(
            full_name=form["full_name"], birth_date=form["birth_date"],
            consent_date=form["consent_date"] or None,
            guardian_id=guardian_id))
    except (DomainError, ValidationError) as exc:
        c.session.rollback()
        return render(request, "clients/student_form.html",
                      {**_student_ctx(p, c, student.client_id, form, student),
                       **form_errors(exc)}, status_code=400)
    return redirect(f"/clientes/{student.client_id}", "Estudiante actualizado.")


@router.post("/estudiantes/{student_id}/soporte")
async def upload_consent(request: Request, student_id: int,
                         p: Principal = Depends(MANAGE_CLIENTS),
                         c: Container = Depends(get_container)) -> Response:
    student = c.students.get(p, student_id)
    form = await request.form()
    file = form.get("file")
    if not isinstance(file, UploadFile) or not file.filename:
        return hx_redirect(f"/clientes/{student.client_id}", "Selecciona un archivo.", "error")
    try:
        c.students.attach_consent_support(p, student_id, await file.read(), file.filename)
    except DomainError as exc:
        return hx_redirect(f"/clientes/{student.client_id}", exc.message, "error")
    return hx_redirect(f"/clientes/{student.client_id}", "Soporte de autorización cargado.")


@router.get("/estudiantes/{student_id}/soporte")
def download_consent(student_id: int,
                     p: Principal = Depends(require(Permission.DOWNLOAD_CONSENT_SUPPORT)),
                     c: Container = Depends(get_container)) -> Response:
    content, ext = c.students.consent_support(p, student_id)
    return Response(content, media_type=CONTENT_TYPES.get(ext, "application/octet-stream"),
                    headers={"Content-Disposition":
                             f'inline; filename="autorizacion-{student_id}.{ext}"'})


# ======================= paquetes =======================
def _package_ctx(p: Principal, c: Container, client_id: int,
                 form: dict[str, Any]) -> dict[str, Any]:
    return {"client": c.clients.get(p, client_id), "form": form,
            "students": [s for s in c.students.list_for_client(p, client_id) if s.is_active],
            "tutors": c.users.active_tutors(), "rates": c.settings.snapshot()}


@router.get("/clientes/{client_id}/paquetes/nuevo")
def new_package_page(request: Request, client_id: int, p: Principal = Depends(MANAGE_PACKAGES),
                     c: Container = Depends(get_container)) -> Response:
    return render(request, "packages/form.html",
                  _package_ctx(p, c, client_id, {"package_type": "INDIVIDUAL", "hours": "",
                                                 "student_ids": [], "tutor_ids": []}))


@router.get("/paquetes/cotizar")
def quote_package(package_type: str = "INDIVIDUAL", hours: str = "",
                  p: Principal = Depends(MANAGE_PACKAGES),
                  c: Container = Depends(get_container)) -> Response:
    """Fragmento HTMX con el valor calculado en vivo con la tarifa vigente."""
    try:
        ptype = PackageType(package_type)
        q = c.packages.quote(ptype, minutes_from_hours(hours))
    except (ValueError, DomainError):
        return HTMLResponse('<p id="quote" class="text-gray-500">Escribe las horas para '
                            'calcular el valor.</p>')
    return HTMLResponse(f'<p id="quote" class="text-lg">Valor del paquete: '
                        f'<strong class="tabular-nums">{format_cop(q.total_value)}</strong> '
                        f'<span class="text-sm text-gray-500">({format_cop(q.rate_per_hour)} '
                        f'por hora, tarifa {ptype.label.lower()})</span></p>')


@router.post("/clientes/{client_id}/paquetes/nuevo")
async def create_package(request: Request, client_id: int,
                         p: Principal = Depends(MANAGE_PACKAGES),
                         c: Container = Depends(get_container)) -> Response:
    raw = await request.form()
    form = {"package_type": str(raw.get("package_type") or ""),
            "hours": str(raw.get("hours") or ""),
            "student_ids": _ids(raw.getlist("student_ids")),
            "tutor_ids": _ids(raw.getlist("tutor_ids"))}
    try:
        package = c.packages.create(p, PackageCreate(
            client_id=client_id, package_type=form["package_type"],
            purchased_minutes=minutes_from_hours(form["hours"]),  # type: ignore[arg-type]
            student_ids=form["student_ids"],
            tutor_ids=form["tutor_ids"]))
    except (DomainError, ValidationError) as exc:
        return render(request, "packages/form.html",
                      {**_package_ctx(p, c, client_id, form), **form_errors(exc)},
                      status_code=400)
    return redirect(f"/paquetes/{package.id}",
                    f"Paquete creado por {format_cop(package.total_value)}.")


def _package_detail_ctx(p: Principal, c: Container, package_id: int) -> dict[str, Any]:
    package = c.packages.get(p, package_id)
    students = c.students.names(package.student_ids)
    tutors = {u.id: u.full_name for u in c.users.list(p)}
    return {"package": package, "client": c.clients.get(p, package.client_id),
            "student_names": students, "tutor_names": tutors,
            "settlements": c.packages.settlements_for(p, package_id),
            "active_tutors": c.users.active_tutors(), "today": c.clock.today()}


@router.get("/paquetes/alertas")
def alerts_page(request: Request, p: Principal = Depends(require(Permission.VIEW_PACKAGE_ALERTS)),
                c: Container = Depends(get_container)) -> Response:
    alerts = c.packages.list_alerts(p)
    clients = {a.client_id: c.clients.name_of(a.client_id) for a in alerts}
    labels = c.packages.labels([a.id for a in alerts])
    return render(request, "packages/alerts.html",
                  {"alerts": alerts, "clients": clients, "labels": labels})


@router.get("/paquetes/{package_id}")
def package_detail(request: Request, package_id: int, p: Principal = Depends(VIEW_PACKAGES),
                   c: Container = Depends(get_container)) -> Response:
    return render(request, "packages/detail.html", _package_detail_ctx(p, c, package_id))


@router.post("/paquetes/{package_id}/pagado")
def mark_package_paid(package_id: int, paid_on: str = Form(""),
                      p: Principal = Depends(MANAGE_PACKAGES),
                      c: Container = Depends(get_container)) -> Response:
    try:
        c.packages.mark_paid(p, package_id, date.fromisoformat(paid_on))
    except ValueError:
        return redirect(f"/paquetes/{package_id}", "Indica una fecha de pago válida.", "error")
    except DomainError as exc:
        return redirect(f"/paquetes/{package_id}", exc.message, "error")
    return redirect(f"/paquetes/{package_id}", "Paquete marcado como pagado.")


@router.post("/paquetes/{package_id}/cerrar")
def close_package(package_id: int, p: Principal = Depends(MANAGE_PACKAGES),
                  c: Container = Depends(get_container)) -> Response:
    try:
        c.packages.close(p, package_id)
    except DomainError as exc:
        return redirect(f"/paquetes/{package_id}", exc.message, "error")
    return redirect(f"/paquetes/{package_id}", "Paquete cerrado.")


@router.post("/paquetes/{package_id}/tutores")
async def reassign_tutors(request: Request, package_id: int,
                          p: Principal = Depends(MANAGE_PACKAGES),
                          c: Container = Depends(get_container)) -> Response:
    raw = await request.form()
    try:
        c.packages.reassign_tutors(p, package_id, _ids(raw.getlist("tutor_ids")))
    except DomainError as exc:
        return redirect(f"/paquetes/{package_id}", exc.message, "error")
    return redirect(f"/paquetes/{package_id}", "Tutores actualizados.")


@router.get("/paquetes/{package_id}/saldar")
def settle_page(request: Request, package_id: int, p: Principal = Depends(MANAGE_PACKAGES),
                c: Container = Depends(get_container)) -> Response:
    ctx = _package_detail_ctx(p, c, package_id)
    package = ctx["package"]
    targets = [pk for pk in c.packages.list(p, client_id=package.client_id)
               if pk.id != package.id and pk.is_active]
    extra = c.settings.snapshot().extra_hour_price
    return render(request, "packages/settle_debt.html",
                  {**ctx, "targets": targets, "extra_price": extra,
                   "extra_amount": extra * package.debt_minutes / 60,
                   "labels": c.packages.labels([t.id for t in targets])})


@router.post("/paquetes/{package_id}/saldar")
def settle_submit(package_id: int, method: str = Form(""), target_package_id: str = Form(""),
                  p: Principal = Depends(MANAGE_PACKAGES),
                  c: Container = Depends(get_container)) -> Response:
    try:
        data = SettleDebtRequest(method=method,
                                 target_package_id=target_package_id or None)
        settlement = c.packages.settle_debt(p, package_id, data)
    except (DomainError, ValidationError) as exc:
        message = getattr(exc, "message", "Selecciona cómo saldar la deuda.")
        return redirect(f"/paquetes/{package_id}/saldar", message, "error")
    if settlement.method is SettlementMethod.EXTRA_CHARGE:
        msg = (f"Deuda saldada con cargo extra de {format_cop(settlement.amount)} "
               "(pendiente de pago).")
    else:
        msg = (f"Deuda descontada del paquete #{settlement.target_package_id}; "
               "este paquete se cerró.")
    return redirect(f"/paquetes/{package_id}", msg)


@router.post("/cargos/{settlement_id}/pagado")
def mark_settlement_paid(settlement_id: int, package_id: int = Form(...),
                         paid_on: str = Form(""), p: Principal = Depends(MANAGE_PACKAGES),
                         c: Container = Depends(get_container)) -> Response:
    try:
        c.packages.mark_settlement_paid(p, settlement_id, date.fromisoformat(paid_on))
    except ValueError:
        return redirect(f"/paquetes/{package_id}", "Indica una fecha de pago válida.", "error")
    except DomainError as exc:
        return redirect(f"/paquetes/{package_id}", exc.message, "error")
    return redirect(f"/paquetes/{package_id}", "Cargo extra marcado como pagado.")
