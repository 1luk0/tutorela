"""Repositorio SQLAlchemy de usuarios."""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security.rbac import Role
from app.modules.users.interfaces import IUserRepository
from app.modules.users.models import User


class SqlUserRepository(IUserRepository):
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, entity_id: int) -> User | None:
        return self._s.get(User, entity_id)

    def add(self, entity: User) -> User:
        self._s.add(entity)
        self._s.flush()
        return entity

    def get_by_email(self, email: str) -> User | None:
        return self._s.scalar(select(User).where(User.email == email.strip().lower()))

    def get_by_document(self, document_number: str) -> User | None:
        return self._s.scalar(select(User).where(User.document_number == document_number))

    def list(self, role: Role | None = None, active: bool | None = None,
             q: str | None = None) -> list[User]:
        stmt = select(User)
        if role is not None:
            stmt = stmt.where(User.role == role)
        if active is not None:
            stmt = stmt.where(User.is_active == active)
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(or_(User.full_name.like(like), User.email.like(like),
                                  User.document_number.like(like)))
        return list(self._s.scalars(stmt.order_by(User.full_name)))
