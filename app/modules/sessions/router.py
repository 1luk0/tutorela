"""API de clases (/api/v1/sessions)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.core.container import Container, get_container
from app.core.security.rbac import Permission, Principal, get_principal, require
from app.modules.sessions.models import SessionStatus
from app.modules.sessions.schemas import (
    ChecksUpdate,
    RegistrationResult,
    SessionCreate,
    SessionDelete,
    SessionDTO,
    SessionUpdate,
)

router = APIRouter(prefix="/api/v1/sessions", tags=["sessions"])


def _session_reader(p: Principal = Depends(get_principal)) -> Principal:
    if not p.can(Permission.VIEW_ALL_SESSIONS):
        p.require(Permission.VIEW_OWN_SESSIONS)
    return p


@router.get("/form-options")
def form_options(p: Principal = Depends(require(Permission.REGISTER_SESSIONS)),
                 c: Container = Depends(get_container)) -> dict[str, object]:
    opts = c.sessions.form_options(p)
    snap = opts["settings"]
    cut = opts["cut"]
    return {"packages": [pk.model_dump(mode="json") for pk in opts["packages"]],
            "settings": {"tutor_rate_individual": str(snap.tutor_rate_individual),
                         "tutor_rate_group": str(snap.tutor_rate_group),
                         "transport_allowance": str(snap.transport_allowance),
                         "materials_cap_per_hour": str(snap.materials_cap_per_hour)},
            "cut": {"id": cut.id, "cut_date": cut.cut_date.isoformat(),
                    "registration_deadline": cut.registration_deadline.isoformat()},
            "today": opts["today"].isoformat()}


@router.post("", status_code=201)
def register(data: SessionCreate, p: Principal = Depends(require(Permission.REGISTER_SESSIONS)),
             c: Container = Depends(get_container)) -> dict[str, object]:
    r: RegistrationResult = c.sessions.register(p, data)
    return {"id": r.session.id, "total_amount": str(r.session.total_amount),
            "cut": {"id": r.cut_id, "cut_date": r.cut_date.isoformat(),
                    "deferred_to_next": r.deferred_to_next},
            "package_balance_minutes": r.package_balance_minutes, "debt_alert": r.debt_alert,
            "session": r.session.model_dump(mode="json")}


@router.get("", response_model=list[SessionDTO])
def list_sessions(cut_id: int | None = None, tutor_id: int | None = None,
                  status: SessionStatus | None = None, p: Principal = Depends(_session_reader),
                  c: Container = Depends(get_container)) -> list[SessionDTO]:
    return c.sessions.list(p, cut_id, tutor_id, status)  # type: ignore[no-any-return]


@router.get("/{session_id}", response_model=SessionDTO)
def get_session(session_id: int, p: Principal = Depends(_session_reader),
                c: Container = Depends(get_container)) -> SessionDTO:
    return c.sessions.get(p, session_id)  # type: ignore[no-any-return]


@router.patch("/{session_id}", response_model=SessionDTO)
def edit_session(session_id: int, data: SessionUpdate, p: Principal = Depends(_session_reader),
                 c: Container = Depends(get_container)) -> SessionDTO:
    return c.sessions.edit(p, session_id, data)  # type: ignore[no-any-return]


@router.delete("/{session_id}", status_code=204)
def delete_session(session_id: int, data: SessionDelete | None = None,
                   p: Principal = Depends(_session_reader),
                   c: Container = Depends(get_container)) -> Response:
    c.sessions.delete(p, session_id, data.reason if data else None)
    return Response(status_code=204)


@router.put("/{session_id}/checks", response_model=SessionDTO)
def set_checks(session_id: int, data: ChecksUpdate,
               p: Principal = Depends(require(Permission.AUDIT_SESSIONS)),
               c: Container = Depends(get_container)) -> SessionDTO:
    return c.sessions.set_checks(p, session_id, data)  # type: ignore[no-any-return]
