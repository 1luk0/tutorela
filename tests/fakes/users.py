from __future__ import annotations

from app.core.security.rbac import Role
from app.modules.users.interfaces import IUserRepository
from app.modules.users.models import User
from tests.fakes.infra import InMemoryRepository


class InMemoryUserRepository(InMemoryRepository[User], IUserRepository):
    def get_by_email(self, email: str) -> User | None:
        email = email.strip().lower()
        return next((u for u in self.items.values() if u.email == email), None)

    def get_by_document(self, document_number: str) -> User | None:
        return next((u for u in self.items.values() if u.document_number == document_number),
                    None)

    def list(self, role: Role | None = None, active: bool | None = None,
             q: str | None = None) -> list[User]:
        result = list(self.items.values())
        if role is not None:
            result = [u for u in result if u.role == role]
        if active is not None:
            result = [u for u in result if u.is_active == active]
        if q:
            result = [u for u in result if q.lower() in u.full_name.lower()]
        return sorted(result, key=lambda u: u.full_name)


class FastHasher:
    """Hasher trivial para pruebas unitarias rápidas (Argon2 se prueba aparte)."""

    def hash(self, password: str) -> str:
        return "h$" + password

    def verify(self, password_hash: str, password: str) -> bool:
        return password_hash == "h$" + password

    def needs_rehash(self, password_hash: str) -> bool:
        return False


def make_user(repo: InMemoryUserRepository, role: Role = Role.TUTOR, name: str = "Ana Tutor",
              doc: str | None = None, email: str | None = None, password: str = "secreto123!",
              active: bool = True) -> User:
    n = len(repo.items) + 1
    user = User(role=role, full_name=name, document_number=doc or f"10000000{n}",
                email=email or f"user{n}@example.com", phone="3001234567",
                password_hash="h$" + password, must_change_password=False, is_active=active)
    return repo.add(user)
