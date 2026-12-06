"""Vistas de notificaciones: contador de la campana, bandeja y envío de novedades."""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.core.container import Container, get_container
from app.core.exceptions import DomainError
from app.core.security.rbac import Permission, Principal, Role, get_principal, require
from app.core.web import redirect, render
from app.modules.notifications.schemas import ManualNotice

router = APIRouter(include_in_schema=False)


@router.get("/notificaciones/contador")
def bell_counter(p: Principal = Depends(get_principal),
                 c: Container = Depends(get_container)) -> Response:
    count = c.notifications.unread_count(p)
    if not count:
        return HTMLResponse('<span id="bell-count" hx-get="/notificaciones/contador" '
                            'hx-trigger="every 60s" hx-swap="outerHTML"></span>')
    label = "99+" if count > 99 else str(count)
    return HTMLResponse(
        f'<span id="bell-count" hx-get="/notificaciones/contador" hx-trigger="every 60s" '
        f'hx-swap="outerHTML" class="absolute -right-0.5 -top-0.5 min-w-[20px] rounded-full '
        f'bg-red-600 px-1.5 text-center text-xs font-bold leading-5 text-white" '
        f'aria-label="{count} sin leer">{label}</span>')


@router.get("/notificaciones")
def inbox(request: Request, p: Principal = Depends(get_principal),
          c: Container = Depends(get_container)) -> Response:
    items = c.notifications.list_for(p, limit=100)
    return render(request, "notifications/inbox.html", {"items": items})


@router.post("/notificaciones/{notification_id}/leer")
def read_one(notification_id: int, p: Principal = Depends(get_principal),
             c: Container = Depends(get_container)) -> Response:
    n = c.notifications.mark_read(p, notification_id)
    target = n.link_path if n.link_path and n.link_path.startswith("/") else "/notificaciones"
    return redirect(target)


@router.post("/notificaciones/leer-todas")
def read_all(p: Principal = Depends(get_principal),
             c: Container = Depends(get_container)) -> Response:
    count = c.notifications.mark_all_read(p)
    return redirect("/notificaciones", f"{count} notificaciones marcadas como leídas.")


@router.get("/notificaciones/enviar")
def send_page(request: Request, p: Principal = Depends(require(Permission.SEND_NOTIFICATIONS)),
              c: Container = Depends(get_container)) -> Response:
    tutors = c.users.list(p, role=Role.TUTOR, active=True)
    return render(request, "notifications/send.html", {"tutors": tutors, "form": {}})


@router.post("/notificaciones/enviar")
async def send_submit(request: Request,
                      p: Principal = Depends(require(Permission.SEND_NOTIFICATIONS)),
                      c: Container = Depends(get_container),
                      title: str = Form(""), message: str = Form("")) -> Response:
    form = await request.form()
    tutor_ids = [int(str(v)) for v in form.getlist("tutor_ids") if str(v).isdigit()]
    try:
        notice = ManualNotice(tutor_ids=tutor_ids, title=title, message=message)
        sent = c.notifications.send_manual(p, notice)
    except (DomainError, ValueError) as exc:
        tutors = c.users.list(p, role=Role.TUTOR, active=True)
        msg = getattr(exc, "message", None) or "Selecciona al menos un tutor y escribe el " \
                                                 "título y el mensaje (mínimo 3 caracteres)."
        return render(request, "notifications/send.html",
                      {"tutors": tutors, "error": msg,
                       "form": {"title": title, "message": message, "tutor_ids": tutor_ids}},
                      status_code=400)
    return redirect("/notificaciones/enviar", f"Novedad enviada a {sent} tutor(es).")
