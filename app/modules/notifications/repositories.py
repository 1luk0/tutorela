from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.notifications.interfaces import INotificationRepository
from app.modules.notifications.models import Notification


class SqlNotificationRepository(INotificationRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> Notification | None:
        return self._s.get(Notification, entity_id)

    def add(self, entity: Notification) -> Notification:
        self._s.add(entity)
        self._s.flush()
        return entity

    def list_for(self, recipient_id: int, unread_only: bool = False,
                 limit: int = 50) -> list[Notification]:
        stmt = select(Notification).where(Notification.recipient_id == recipient_id)
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        stmt = stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
        return list(self._s.scalars(stmt))

    def unread_count(self, recipient_id: int) -> int:
        stmt = select(func.count(Notification.id)).where(
            Notification.recipient_id == recipient_id, Notification.is_read.is_(False))
        return int(self._s.scalar(stmt) or 0)

    def unread_for(self, recipient_id: int) -> list[Notification]:
        return self.list_for(recipient_id, unread_only=True, limit=1000)
