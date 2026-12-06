from __future__ import annotations

from app.modules.notifications.interfaces import INotificationRepository
from app.modules.notifications.models import Notification
from tests.fakes.infra import InMemoryRepository


class InMemoryNotificationRepository(InMemoryRepository[Notification], INotificationRepository):
    def list_for(self, recipient_id: int, unread_only: bool = False,
                 limit: int = 50) -> list[Notification]:
        items = [n for n in self.items.values() if n.recipient_id == recipient_id
                 and (not unread_only or not n.is_read)]
        return sorted(items, key=lambda n: -n.id)[:limit]

    def unread_count(self, recipient_id: int) -> int:
        return len(self.unread_for(recipient_id))

    def unread_for(self, recipient_id: int) -> list[Notification]:
        return [n for n in self.items.values() if n.recipient_id == recipient_id
                and not n.is_read]

    def of_type(self, type_: str) -> list[Notification]:
        return [n for n in self.items.values() if n.type == type_]
