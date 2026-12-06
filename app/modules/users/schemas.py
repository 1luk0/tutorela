"""DTOs del módulo users (públicos para otros módulos)."""

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core.security.rbac import Role

_DOC_RE = re.compile(r"^\d{6,10}$")
_PHONE_RE = re.compile(r"^\+?\d{7,15}$")


def _clean_phone(value: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", value)
    if not _PHONE_RE.match(cleaned):
        raise ValueError("Teléfono inválido: usa solo números (7 a 15 dígitos).")
    return cleaned


class UserDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: Role
    full_name: str
    document_number: str
    email: str
    phone: str
    is_active: bool
    must_change_password: bool
    last_login_at: datetime | None = None

    @property
    def role_label(self) -> str:
        return self.role.label


class AuthRecord(BaseModel):
    """Datos mínimos para validar una sesión (uso exclusivo del módulo auth)."""

    id: int
    role: Role
    full_name: str
    is_active: bool
    credentials_version: int
    must_change_password: bool


class UserCreate(BaseModel):
    role: Role
    full_name: str = Field(min_length=3, max_length=150)
    document_number: str = Field(max_length=20)
    email: EmailStr
    phone: str = Field(max_length=20)

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        return " ".join(v.split())

    @field_validator("document_number")
    @classmethod
    def _doc(cls, v: str) -> str:
        v = v.replace(".", "").strip()
        if not _DOC_RE.match(v):
            raise ValueError("La cédula debe tener entre 6 y 10 dígitos numéricos.")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        return _clean_phone(v)

    @field_validator("role")
    @classmethod
    def _role(cls, v: Role) -> Role:
        if v == Role.OWNER:
            raise ValueError("Solo se pueden crear tutores o auxiliares contables.")
        return v


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=3, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _clean_phone(v) if v is not None else None


class UserCreated(BaseModel):
    user: UserDTO
    temporary_password: str
