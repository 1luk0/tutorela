"""Notificaciones internas (campana). data-model.md §3.15."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, Enum, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_ARGS, Base, DateTime6, IdType, TimestampMixin


class NotificationType(StrEnum):
    REGISTRATION_REMINDER = "REGISTRATION_REMINDER"
    MANUAL_NOTICE = "MANUAL_NOTICE"
    SESSION_CORRECTED = "SESSION_CORRECTED"
    INVOICE_GENERATED = "INVOICE_GENERATED"
    INVOICE_REJECTED = "INVOICE_REJECTED"
    INVOICE_PAID = "INVOICE_PAID"
    DEBT_ALERT = "DEBT_ALERT"


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notif_recipient", "recipient_id", "is_read", "created_at"),
                      MYSQL_TABLE_ARGS)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    recipient_id: Mapped[int] = mapped_column(IdType, ForeignKey("users.id",
                                                                 ondelete="RESTRICT"),
                                              nullable=False)
    type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, name="notification_type",
             values_callable=lambda e: [m.value for m in e]), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    message: Mapped[str] = mapped_column(String(1000), nullable=False)
    link_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)
    created_by: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                      ondelete="RESTRICT"),
                                                   nullable=True)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("is_read", False)
        super().__init__(**kwargs)

    def mark_read(self, now: datetime) -> None:
        if not self.is_read:
            self.is_read = True
            self.read_at = now
