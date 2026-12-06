"""Casos de uso de usuarios internos (FR-001, FR-002, FR-006, FR-008)."""

from __future__ import annotations

import builtins
from collections.abc import Callable
from datetime import datetime

from app.core.audit import IAuditLogger
from app.core.exceptions import BusinessRuleViolation, Conflict, NotFound
from app.core.security.passwords import PasswordHasher, generate_temporary_password
from app.core.security.rbac import Permission, Principal, Role
from app.modules.users.interfaces import IUserRepository
from app.modules.users.models import User
from app.modules.users.schemas import AuthRecord, UserCreate, UserCreated, UserDTO, UserUpdate

MIN_PASSWORD_LENGTH = 10


class UserService:
    def __init__(self, users: IUserRepository, hasher: PasswordHasher, audit: IAuditLogger,
                 now: Callable[[], datetime],
                 password_generator: Callable[[], str] = generate_temporary_password) -> None:
        self._users = users
        self._hasher = hasher
        self._audit = audit
        self._now = now
        self._gen = password_generator

    # ---- consultas públicas para otros módulos ----
    def get(self, user_id: int) -> UserDTO:
        return UserDTO.model_validate(self._get(user_id))

    def find(self, user_id: int) -> UserDTO | None:
        user = self._users.get(user_id)
        return UserDTO.model_validate(user) if user else None

    def get_visible(self, actor: Principal, user_id: int) -> UserDTO:
        """Detalle para la API: el Auxiliar solo consulta tutores."""
        actor.require(Permission.VIEW_USERS)
        user = self._get(user_id)
        if not actor.can(Permission.MANAGE_USERS) and user.role != Role.TUTOR:
            raise NotFound("El usuario no existe.")
        return UserDTO.model_validate(user)

    def list(self, actor: Principal, role: Role | None = None, active: bool | None = None,
             q: str | None = None) -> list[UserDTO]:
        actor.require(Permission.VIEW_USERS)
        if not actor.can(Permission.MANAGE_USERS):
            role = Role.TUTOR  # el Auxiliar solo consulta tutores
        return [UserDTO.model_validate(u) for u in self._users.list(role, active, q)]

    def active_tutors(self) -> builtins.list[UserDTO]:
        return [UserDTO.model_validate(u) for u in self._users.list(Role.TUTOR, True)]

    def ensure_active_tutors(self, tutor_ids: builtins.list[int]) -> None:
        for tid in tutor_ids:
            user = self._users.get(tid)
            if user is None or user.role != Role.TUTOR or not user.is_active:
                raise BusinessRuleViolation(f"El usuario {tid} no es un tutor activo.",
                                            code="INVALID_TUTOR")

    def ids_by_role(self, role: Role) -> builtins.list[int]:
        return [u.id for u in self._users.list(role, True)]

    # ---- autenticación (uso del módulo auth) ----
    def verify_credentials(self, email: str, password: str) -> AuthRecord | None:
        user = self._users.get_by_email(email)
        if user is None:
            self._hasher.hash(password)  # tiempo constante aproximado
            return None
        if not self._hasher.verify(user.password_hash, password):
            return None
        if self._hasher.needs_rehash(user.password_hash):
            user.password_hash = self._hasher.hash(password)
        return self._auth_record(user)

    def auth_record(self, user_id: int) -> AuthRecord | None:
        user = self._users.get(user_id)
        return self._auth_record(user) if user else None

    def record_login(self, user_id: int) -> None:
        self._get(user_id).last_login_at = self._now()

    def change_own_password(self, user_id: int, current: str, new: str) -> AuthRecord:
        user = self._get(user_id)
        if not self._hasher.verify(user.password_hash, current):
            raise BusinessRuleViolation("La contraseña actual no es correcta.",
                                        code="WRONG_PASSWORD",
                                        fields={"current_password": "Contraseña incorrecta."})
        self._validate_password(new)
        if self._hasher.verify(user.password_hash, new):
            raise BusinessRuleViolation("La nueva contraseña debe ser distinta a la actual.",
                                        code="SAME_PASSWORD")
        user.set_password(self._hasher.hash(new), must_change=False)
        self._audit.record(actor_id=user.id, action="PASSWORD_CHANGED", entity_type="user",
                           entity_id=user.id)
        return self._auth_record(user)

    # ---- administración (solo Dueña) ----
    def create(self, actor: Principal, data: UserCreate) -> UserCreated:
        actor.require(Permission.MANAGE_USERS)
        if data.role == Role.OWNER:
            raise BusinessRuleViolation("Solo se pueden crear tutores o auxiliares contables.")
        if self._users.get_by_document(data.document_number):
            raise Conflict("Ya existe un usuario con esa cédula.", code="DUPLICATE_DOCUMENT",
                           fields={"document_number": "Cédula ya registrada."})
        if self._users.get_by_email(str(data.email)):
            raise Conflict("Ya existe un usuario con ese correo.", code="DUPLICATE_EMAIL",
                           fields={"email": "Correo ya registrado."})
        temporary = self._gen()
        user = User(role=data.role, full_name=data.full_name,
                    document_number=data.document_number, email=str(data.email),
                    phone=data.phone, password_hash=self._hasher.hash(temporary),
                    must_change_password=True)
        self._users.add(user)
        self._audit.record(actor_id=actor.id, action="USER_CREATED", entity_type="user",
                           entity_id=user.id, after=self._snapshot(user))
        return UserCreated(user=UserDTO.model_validate(user), temporary_password=temporary)

    def update_contact(self, actor: Principal, user_id: int, data: UserUpdate) -> UserDTO:
        actor.require(Permission.MANAGE_USERS)
        user = self._get(user_id)
        before = self._snapshot(user)
        if data.email is not None and str(data.email).lower() != user.email:
            other = self._users.get_by_email(str(data.email))
            if other and other.id != user.id:
                raise Conflict("Ya existe un usuario con ese correo.", code="DUPLICATE_EMAIL")
            user.email = str(data.email).lower()
        if data.full_name is not None:
            user.full_name = " ".join(data.full_name.split())
        if data.phone is not None:
            user.phone = data.phone
        self._audit.record(actor_id=actor.id, action="USER_UPDATED", entity_type="user",
                           entity_id=user.id, before=before, after=self._snapshot(user))
        return UserDTO.model_validate(user)

    def deactivate(self, actor: Principal, user_id: int) -> UserDTO:
        actor.require(Permission.MANAGE_USERS)
        user = self._get(user_id)
        if user.role == Role.OWNER:
            raise BusinessRuleViolation("No se puede desactivar la cuenta de la Dueña.")
        user.deactivate()
        self._audit.record(actor_id=actor.id, action="USER_DEACTIVATED", entity_type="user",
                           entity_id=user.id)
        return UserDTO.model_validate(user)

    def activate(self, actor: Principal, user_id: int) -> UserDTO:
        actor.require(Permission.MANAGE_USERS)
        user = self._get(user_id)
        user.activate()
        self._audit.record(actor_id=actor.id, action="USER_ACTIVATED", entity_type="user",
                           entity_id=user.id)
        return UserDTO.model_validate(user)

    def reset_password(self, actor: Principal, user_id: int) -> str:
        actor.require(Permission.MANAGE_USERS)
        user = self._get(user_id)
        temporary = self._gen()
        user.set_password(self._hasher.hash(temporary), must_change=True)
        self._audit.record(actor_id=actor.id, action="PASSWORD_RESET", entity_type="user",
                           entity_id=user.id)
        return temporary

    def create_owner(self, full_name: str, document_number: str, email: str, phone: str,
                     password: str) -> UserDTO:
        """Arranque inicial (CLI). Solo si no existe otra Dueña."""
        if self._users.list(Role.OWNER):
            raise Conflict("Ya existe una cuenta de Dueña.")
        self._validate_password(password)
        user = User(role=Role.OWNER, full_name=full_name, document_number=document_number,
                    email=email.strip().lower(), phone=phone,
                    password_hash=self._hasher.hash(password),
                    must_change_password=False)
        self._users.add(user)
        return UserDTO.model_validate(user)

    def reset_owner_password(self, email: str, password: str) -> UserDTO:
        """Recuperación por consola (CLI) de la cuenta de la Dueña: fija la contraseña dada."""
        user = self._users.get_by_email(email.strip().lower())
        if user is None or user.role is not Role.OWNER:
            raise NotFound("No existe una cuenta de Dueña con ese correo.")
        self._validate_password(password)
        user.set_password(self._hasher.hash(password), must_change=False)
        self._audit.record(actor_id=None, action="PASSWORD_RESET_CLI", entity_type="user",
                           entity_id=user.id)
        return UserDTO.model_validate(user)

    # ---- privados ----
    def _get(self, user_id: int) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFound("El usuario no existe.")
        return user

    @staticmethod
    def _validate_password(password: str) -> None:
        if len(password) < MIN_PASSWORD_LENGTH:
            raise BusinessRuleViolation(
                f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.",
                code="WEAK_PASSWORD", fields={"new_password": "Mínimo 10 caracteres."})

    @staticmethod
    def _auth_record(user: User) -> AuthRecord:
        return AuthRecord(id=user.id, role=user.role, full_name=user.full_name,
                          is_active=user.is_active,
                          credentials_version=user.credentials_version,
                          must_change_password=user.must_change_password)

    @staticmethod
    def _snapshot(user: User) -> dict[str, object]:
        return {"role": user.role.value, "full_name": user.full_name,
                "document_number": user.document_number, "email": user.email,
                "phone": user.phone, "is_active": user.is_active}
