"""Notificaciones internas: envío desde otros módulos, campana y novedades manuales."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from app.core.exceptions import NotFound
from app.core.security.rbac import Permission, Principal, Role
from app.modules.notifications.interfaces import INotificationRepository
from app.modules.notifications.models import Notification, NotificationType
from app.modules.notifications.schemas import ManualNotice, NotificationDTO
from app.modules.users.services import UserService


class NotificationService:
    def __init__(self, notifications: INotificationRepository, users: UserService,
                 now: Callable[[], datetime]) -> None:
        self._repo = notifications
        self._users = users
        self._now = now

    # ---- API pública para otros módulos ----
    def notify(self, recipient_ids: list[int], type_: NotificationType, title: str,
               message: str, link_path: str | None = None,
               created_by: int | None = None) -> list[int]:
        ids = []
        for rid in dict.fromkeys(recipient_ids):
            n = self._repo.add(Notification(recipient_id=rid, type=type_, title=title[:120],
                                            message=message[:1000], link_path=link_path,
                                            created_by=created_by or None))
            ids.append(n.id)
        return ids

    def notify_role(self, role: Role, type_: NotificationType, title: str, message: str,
                    link_path: str | None = None, created_by: int | None = None) -> list[int]:
        return self.notify(self._users.ids_by_role(role), type_, title, message, link_path,
                           created_by)

    # ---- campana del usuario ----
    def list_for(self, actor: Principal, unread_only: bool = False,
                 limit: int = 50) -> list[NotificationDTO]:
        return [NotificationDTO.model_validate(n)
                for n in self._repo.list_for(actor.id, unread_only, limit)]

    def unread_count(self, actor: Principal) -> int:
        return self._repo.unread_count(actor.id)

    def mark_read(self, actor: Principal, notification_id: int) -> NotificationDTO:
        n = self._repo.get(notification_id)
        if n is None or n.recipient_id != actor.id:
            raise NotFound("La notificación no existe.")
        n.mark_read(self._now())
        return NotificationDTO.model_validate(n)

    def mark_all_read(self, actor: Principal) -> int:
        items = self._repo.unread_for(actor.id)
        now = self._now()
        for n in items:
            n.mark_read(now)
        return len(items)

    # ---- novedades manuales (Auxiliar / Dueña) ----
    def send_manual(self, actor: Principal, notice: ManualNotice) -> int:
        actor.require(Permission.SEND_NOTIFICATIONS)
        self._users.ensure_active_tutors(notice.tutor_ids)
        return len(self.notify(notice.tutor_ids, NotificationType.MANUAL_NOTICE, notice.title,
                               notice.message, created_by=actor.id))
