"""Contratos del módulo users."""

from __future__ import annotations

from abc import abstractmethod

from app.core.security.rbac import Role
from app.modules.users.models import User
from app.shared.interfaces import IRepository


class IUserRepository(IRepository[User]):
    @abstractmethod
    def get_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    def get_by_document(self, document_number: str) -> User | None: ...

    @abstractmethod
    def list(self, role: Role | None = None, active: bool | None = None,
             q: str | None = None) -> list[User]: ...
