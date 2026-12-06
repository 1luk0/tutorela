from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.notifications.models import NotificationType

__all__ = ["ManualNotice", "NotificationDTO", "NotificationType", "UnreadCount"]


class NotificationDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: NotificationType
    title: str
    message: str
    link_path: str | None
    is_read: bool
    created_at: datetime


class ManualNotice(BaseModel):
    tutor_ids: list[int] = Field(min_length=1, max_length=100)
    title: str = Field(min_length=3, max_length=120)
    message: str = Field(min_length=3, max_length=1000)

    @field_validator("title", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class UnreadCount(BaseModel):
    count: int
