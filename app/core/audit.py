"""Registro de auditoría append-only de acciones críticas (FR-043). data-model.md §3.16."""

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.database import MYSQL_TABLE_ARGS, Base, DateTime6, IdType, utcnow


class AuditLog(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_entity", "entity_type", "entity_id"),
        Index("ix_audit_actor", "actor_id", "created_at"),
        MYSQL_TABLE_ARGS,
    )

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    actor_id: Mapped[int | None] = mapped_column(IdType, ForeignKey("users.id",
                                                                    ondelete="RESTRICT"),
                                                 nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[int] = mapped_column(IdType, nullable=False)
    before_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    after_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime6, default=utcnow, nullable=False)


def _jsonable(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if data is None:
        return None

    def default(value: Any) -> Any:
        if isinstance(value, Decimal):
            return str(value)
        if isinstance(value, (date, datetime)):
            return value.isoformat()
        if hasattr(value, "value"):
            return value.value
        return str(value)

    result: dict[str, Any] = json.loads(json.dumps(data, default=default))
    return result


class IAuditLogger:
    """Interfaz mínima para registrar auditoría (permite fakes en pruebas)."""

    def record(self, *, actor_id: int | None, action: str, entity_type: str, entity_id: int,
               before: dict[str, Any] | None = None, after: dict[str, Any] | None = None,
               reason: str | None = None) -> None:
        raise NotImplementedError


class AuditLogger(IAuditLogger):
    def __init__(self, session: Session, ip_address: str | None = None) -> None:
        self._session = session
        self._ip = ip_address

    def record(self, *, actor_id: int | None, action: str, entity_type: str, entity_id: int,
               before: dict[str, Any] | None = None, after: dict[str, Any] | None = None,
               reason: str | None = None) -> None:
        self._session.add(AuditLog(
            actor_id=actor_id or None, action=action, entity_type=entity_type,
            entity_id=entity_id, before_data=_jsonable(before), after_data=_jsonable(after),
            reason=reason, ip_address=self._ip,
        ))

    def for_entity(self, entity_type: str, entity_id: int) -> list[AuditLog]:
        stmt = (select(AuditLog).where(AuditLog.entity_type == entity_type,
                                       AuditLog.entity_id == entity_id)
                .order_by(AuditLog.created_at))
        return list(self._session.scalars(stmt))


class InMemoryAuditLogger(IAuditLogger):
    """Implementación para pruebas unitarias."""

    def __init__(self) -> None:
        self.entries: list[dict[str, Any]] = []

    def record(self, *, actor_id: int | None, action: str, entity_type: str, entity_id: int,
               before: dict[str, Any] | None = None, after: dict[str, Any] | None = None,
               reason: str | None = None) -> None:
        self.entries.append({"actor_id": actor_id, "action": action, "entity_type": entity_type,
                             "entity_id": entity_id, "before": _jsonable(before),
                             "after": _jsonable(after), "reason": reason})
