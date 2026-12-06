"""Entidad User (data-model.md §3.1). Clientes y estudiantes NO son usuarios."""

from datetime import datetime

from sqlalchemy import Boolean, Enum, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import (
    MYSQL_TABLE_ARGS,
    Base,
    DateTime6,
    IdType,
    TimestampMixin,
    UIntType,
)
from app.core.security.rbac import Role


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_role_active", "role", "is_active"), MYSQL_TABLE_ARGS)

    id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role", native_enum=True,
                                            values_callable=lambda e: [m.value for m in e]),
                                       nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    document_number: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True)
    phone: Mapped[str] = mapped_column(String(20), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    credentials_version: Mapped[int] = mapped_column(UIntType, nullable=False, default=1)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime6, nullable=True)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("credentials_version", 1)
        kwargs.setdefault("must_change_password", True)
        kwargs.setdefault("is_active", True)
        if "email" in kwargs:
            kwargs["email"] = str(kwargs["email"]).strip().lower()
        super().__init__(**kwargs)

    def deactivate(self) -> None:
        self.is_active = False
        self.bump_credentials()

    def activate(self) -> None:
        self.is_active = True

    def bump_credentials(self) -> None:
        """Invalida todas las sesiones (JWT) emitidas antes de este cambio."""
        self.credentials_version = (self.credentials_version or 1) + 1

    def set_password(self, password_hash: str, must_change: bool) -> None:
        self.password_hash = password_hash
        self.must_change_password = must_change
        self.bump_credentials()

    @property
    def is_tutor(self) -> bool:
        return self.role == Role.TUTOR
