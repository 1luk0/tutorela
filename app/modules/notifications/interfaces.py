from __future__ import annotations

from abc import abstractmethod

from app.modules.notifications.models import Notification
from app.shared.interfaces import IRepository


class INotificationRepository(IRepository[Notification]):
    @abstractmethod
    def list_for(self, recipient_id: int, unread_only: bool = False,
                 limit: int = 50) -> list[Notification]: ...

    @abstractmethod
    def unread_count(self, recipient_id: int) -> int: ...

    @abstractmethod
    def unread_for(self, recipient_id: int) -> list[Notification]: ...
