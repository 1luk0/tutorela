"""Páginas del tutor: registrar clase (mobile-first), mis clases y corrección."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response
from pydantic import ValidationError

from app.core.container import Container, get_container
from app.core.exceptions import DomainError
from app.core.security.rbac import Permission, Principal, get_principal, require
from app.core.web import form_errors, redirect, render
from app.modules.sessions.fee_calculator import Modality
from app.modules.sessions.schemas import SessionCreate, SessionUpdate
from app.shared.dates import format_date
from app.shared.money import format_cop, format_hours, parse_money

router = APIRouter(include_in_schema=False)
REGISTER = require(Permission.REGISTER_SESSIONS)
QUICK_DURATIONS = [(60, "1 h"), (90, "1,5 h"), (120, "2 h")]


def _int(value: str | None, default: int = 0) -> int:
    try:
        return int(value or default)
    except ValueError:
        return default


def _money(value: str | None) -> Decimal:
    try:
        return parse_money(value or "0")
    except (ValueError, ArithmeticError):
        return Decimal(-1)


def _date(value: str | None, default: date) -> date:
    try:
        return date.fromisoformat(value or "")
    except ValueError:
        return default


def _new_ctx(p: Principal, c: Container, form: dict[str, Any]) -> dict[str, Any]:
    opts = c.sessions.form_options(p)
    return {**opts, "form": form, "quick": QUICK_DURATIONS, "modalities": list(Modality)}


@router.get("/tutor/clases/nueva")
def new_session_page(request: Request, p: Principal = Depends(REGISTER),
                     c: Container = Depends(get_container)) -> Response:
    today = c.clock.today()
    form = {"session_date": today.isoformat(), "duration_minutes": 60, "modality": "IN_PERSON",
            "materials_amount": "", "package_id": ""}
    ctx = _new_ctx(p, c, form)
    if len(ctx["packages"]) == 1:
        form["package_id"] = str(ctx["packages"][0].id)
    return render(request, "sessions/new.html", ctx)


@router.get("/tutor/clases/calcular")
def quote(request: Request, package_id: str = "", duration_minutes: str = "60",
          modality: str = "IN_PERSON", materials_amount: str = "", session_date: str = "",
          p: Principal = Depends(REGISTER), c: Container = Depends(get_container)) -> Response:
    """Fragmento HTMX con el total calculado en vivo y el corte de destino."""
    today = c.clock.today()
    ctx: dict[str, Any] = {"error": None}
    try:
        materials = _money(materials_amount)
        if materials < 0:
            raise ValueError("Escribe los materiales como número, p. ej. 8000.")
        mod = Modality(modality) if modality in Modality.__members__.values() else \
            Modality.IN_PERSON
        ctx["quote"] = c.sessions.quote(p, _int(package_id) or None, _int(duration_minutes, 60),
                                        mod, materials)
    except (DomainError, ValueError) as exc:
        ctx["error"] = getattr(exc, "message", None) or str(exc)
    day = _date(session_date, today)
    if day > today:
        ctx["date_error"] = "La fecha no puede ser futura."
    else:
        ctx["cut"], ctx["deferred"] = c.sessions.cut_preview(day)
    return render(request, "sessions/_quote.html", ctx)


@router.post("/tutor/clases/nueva")
def create_session(request: Request, package_id: str = Form(""), session_date: str = Form(""),
                   duration_minutes: str = Form("60"), modality: str = Form("IN_PERSON"),
                   materials_amount: str = Form(""), p: Principal = Depends(REGISTER),
                   c: Container = Depends(get_container)) -> Response:
    form = {"package_id": package_id, "session_date": session_date,
            "duration_minutes": _int(duration_minutes, 60), "modality": modality,
            "materials_amount": materials_amount}
    try:
        result = c.sessions.register(p, SessionCreate(
            package_id=_int(package_id), session_date=session_date,
            duration_minutes=_int(duration_minutes), modality=modality,
            materials_amount=materials_amount or "0"))
    except (DomainError, ValidationError) as exc:
        return render(request, "sessions/new.html", {**_new_ctx(p, c, form), **form_errors(exc)},
                      status_code=400)
    parts = [f"Clase registrada por {format_cop(result.session.total_amount)} en el corte del "
             f"{format_date(result.cut_date)}."]
    kind = "success"
    if result.deferred_to_next:
        parts.append("Se registró después del plazo, por eso entra al corte siguiente.")
        kind = "warning"
    if result.package_balance_minutes <= 0:
        parts.append(f"El paquete quedó con saldo de {format_hours(result.package_balance_minutes)}"
                     "; se avisó a la administración.")
        kind = "warning"
    return redirect("/tutor/clases/nueva", " ".join(parts), kind)


@router.get("/tutor/clases")
def my_sessions(request: Request, p: Principal = Depends(require(Permission.VIEW_OWN_SESSIONS)),
                c: Container = Depends(get_container)) -> Response:
    views = c.sessions.list_for_tutor(p)
    open_items = [v for v in views if v.session.status in ("PENDIENTE_AUDITORIA", "APLAZADA")]
    closed = [v for v in views if v not in open_items]
    total_open = sum((v.session.total_amount for v in open_items), Decimal(0))
    return render(request, "sessions/list.html",
                  {"open_items": open_items, "closed_items": closed[:50],
                   "total_open": total_open})


def _edit_ctx(p: Principal, c: Container, session_id: int,
              form: dict[str, Any] | None = None) -> dict[str, Any]:
    s = c.sessions.get(p, session_id)
    label = c.sessions.package_labels([s.package_id]).get(s.package_id, "—")
    return {"s": s, "label": label, "is_auditor": p.can(Permission.AUDIT_SESSIONS),
            "quick": QUICK_DURATIONS, "modalities": list(Modality), "today": c.clock.today(),
            "form": form or {"session_date": s.session_date.isoformat(),
                             "duration_minutes": s.duration_minutes,
                             "modality": s.modality.value,
                             "materials_amount": str(int(s.materials_amount)),
                             "reason": ""}}


def _back(p: Principal, cut_id: int) -> str:
    return f"/auditoria/cortes/{cut_id}" if p.can(Permission.AUDIT_SESSIONS) else "/tutor/clases"


@router.get("/clases/{session_id}/editar")
def edit_page(request: Request, session_id: int, p: Principal = Depends(get_principal),
              c: Container = Depends(get_container)) -> Response:
    return render(request, "sessions/edit.html", _edit_ctx(p, c, session_id))


@router.post("/clases/{session_id}/editar")
def edit_submit(request: Request, session_id: int, session_date: str = Form(""),
                duration_minutes: str = Form("60"), modality: str = Form("IN_PERSON"),
                materials_amount: str = Form(""), version: str = Form(""),
                reason: str = Form(""), p: Principal = Depends(get_principal),
                c: Container = Depends(get_container)) -> Response:
    form = {"session_date": session_date, "duration_minutes": _int(duration_minutes, 60),
            "modality": modality, "materials_amount": materials_amount, "reason": reason}
    try:
        s = c.sessions.edit(p, session_id, SessionUpdate(
            session_date=session_date, duration_minutes=_int(duration_minutes),
            modality=modality, materials_amount=materials_amount or "0",
            version=_int(version), reason=reason or None))
    except (DomainError, ValidationError) as exc:
        return render(request, "sessions/edit.html",
                      {**_edit_ctx(p, c, session_id, form), **form_errors(exc)},
                      status_code=400)
    return redirect(_back(p, s.cut_id),
                    f"Clase corregida. Nuevo total: {format_cop(s.total_amount)}.")


@router.post("/clases/{session_id}/eliminar")
def delete_submit(session_id: int, reason: str = Form(""), p: Principal = Depends(get_principal),
                  c: Container = Depends(get_container)) -> Response:
    s = c.sessions.get(p, session_id)
    try:
        c.sessions.delete(p, session_id, reason or None)
    except DomainError as exc:
        return redirect(f"/clases/{session_id}/editar", exc.message, "error")
    return redirect(_back(p, s.cut_id), "Clase eliminada; las horas volvieron al paquete.")
