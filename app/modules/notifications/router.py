"""API de notificaciones (/api/v1/notifications)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.container import Container, get_container
from app.core.security.rbac import Permission, Principal, get_principal, require
from app.modules.notifications.schemas import ManualNotice, NotificationDTO, UnreadCount

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationDTO])
def list_notifications(unread: bool = False, p: Principal = Depends(get_principal),
                       c: Container = Depends(get_container)) -> list[NotificationDTO]:
    return c.notifications.list_for(p, unread)  # type: ignore[no-any-return]


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(p: Principal = Depends(get_principal),
                 c: Container = Depends(get_container)) -> UnreadCount:
    return UnreadCount(count=c.notifications.unread_count(p))


@router.post("/{notification_id}/read", response_model=NotificationDTO)
def mark_read(notification_id: int, p: Principal = Depends(get_principal),
              c: Container = Depends(get_container)) -> NotificationDTO:
    return c.notifications.mark_read(p, notification_id)  # type: ignore[no-any-return]


@router.post("/read-all")
def read_all(p: Principal = Depends(get_principal),
             c: Container = Depends(get_container)) -> dict[str, int]:
    return {"updated": c.notifications.mark_all_read(p)}


@router.post("/send", status_code=201)
def send(data: ManualNotice, p: Principal = Depends(require(Permission.SEND_NOTIFICATIONS)),
         c: Container = Depends(get_container)) -> dict[str, int]:
    return {"sent": c.notifications.send_manual(p, data)}
