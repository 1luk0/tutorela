"""Roles jerárquicos y permisos (Principio V). OWNER ⊇ ACCOUNTANT; TUTOR independiente."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from fastapi import Request

from app.core.exceptions import NotAuthenticated, PermissionDenied


class Role(StrEnum):
    OWNER = "OWNER"
    ACCOUNTANT = "ACCOUNTANT"
    TUTOR = "TUTOR"

    @property
    def label(self) -> str:
        return {"OWNER": "Dueña/Administradora", "ACCOUNTANT": "Auxiliar Contable",
                "TUTOR": "Tutor"}[self.value]


class Permission(StrEnum):
    # Auxiliar Contable
    VIEW_USERS = "VIEW_USERS"
    VIEW_SETTINGS = "VIEW_SETTINGS"
    VIEW_CLIENTS = "VIEW_CLIENTS"
    VIEW_PACKAGES = "VIEW_PACKAGES"
    VIEW_PACKAGE_ALERTS = "VIEW_PACKAGE_ALERTS"
    VIEW_ALL_SESSIONS = "VIEW_ALL_SESSIONS"
    AUDIT_SESSIONS = "AUDIT_SESSIONS"
    APPROVE_CUTS = "APPROVE_CUTS"
    VIEW_ALL_INVOICES = "VIEW_ALL_INVOICES"
    REVIEW_INVOICES = "REVIEW_INVOICES"
    SEND_NOTIFICATIONS = "SEND_NOTIFICATIONS"
    DOWNLOAD_CONSENT_SUPPORT = "DOWNLOAD_CONSENT_SUPPORT"
    # Exclusivos de la Dueña
    MANAGE_USERS = "MANAGE_USERS"
    MANAGE_SETTINGS = "MANAGE_SETTINGS"
    VIEW_SETTINGS_HISTORY = "VIEW_SETTINGS_HISTORY"
    MANAGE_CLIENTS = "MANAGE_CLIENTS"
    MANAGE_PACKAGES = "MANAGE_PACKAGES"
    MARK_INVOICE_PAID = "MARK_INVOICE_PAID"
    VIEW_DASHBOARD = "VIEW_DASHBOARD"
    # Tutor
    REGISTER_SESSIONS = "REGISTER_SESSIONS"
    VIEW_OWN_SESSIONS = "VIEW_OWN_SESSIONS"
    VIEW_OWN_INVOICES = "VIEW_OWN_INVOICES"
    UPLOAD_SIGNED_INVOICE = "UPLOAD_SIGNED_INVOICE"
    VIEW_ASSIGNED_PACKAGES = "VIEW_ASSIGNED_PACKAGES"
    VIEW_CUTS = "VIEW_CUTS"


_ACCOUNTANT: frozenset[Permission] = frozenset({
    Permission.VIEW_USERS, Permission.VIEW_SETTINGS, Permission.VIEW_CLIENTS,
    Permission.VIEW_PACKAGES, Permission.VIEW_PACKAGE_ALERTS, Permission.VIEW_ALL_SESSIONS,
    Permission.AUDIT_SESSIONS, Permission.APPROVE_CUTS, Permission.VIEW_ALL_INVOICES,
    Permission.REVIEW_INVOICES, Permission.SEND_NOTIFICATIONS,
    Permission.DOWNLOAD_CONSENT_SUPPORT, Permission.VIEW_CUTS,
})

_OWNER_OWN: frozenset[Permission] = frozenset({
    Permission.MANAGE_USERS, Permission.MANAGE_SETTINGS, Permission.VIEW_SETTINGS_HISTORY,
    Permission.MANAGE_CLIENTS, Permission.MANAGE_PACKAGES, Permission.MARK_INVOICE_PAID,
    Permission.VIEW_DASHBOARD,
})

_TUTOR: frozenset[Permission] = frozenset({
    Permission.REGISTER_SESSIONS, Permission.VIEW_OWN_SESSIONS, Permission.VIEW_OWN_INVOICES,
    Permission.UPLOAD_SIGNED_INVOICE, Permission.VIEW_ASSIGNED_PACKAGES, Permission.VIEW_CUTS,
})

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ACCOUNTANT: _ACCOUNTANT,
    Role.OWNER: _ACCOUNTANT | _OWNER_OWN,  # herencia: la Dueña hereda al Auxiliar
    Role.TUTOR: _TUTOR,
}


def has_permission(role: Role | str, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS[Role(role)]


@dataclass(frozen=True)
class Principal:
    """Usuario autenticado del request."""

    id: int
    role: Role
    full_name: str
    must_change_password: bool = False

    def can(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)

    def require(self, permission: Permission) -> None:
        if not self.can(permission):
            raise PermissionDenied()

    @property
    def is_owner(self) -> bool:
        return self.role == Role.OWNER

    @property
    def is_tutor(self) -> bool:
        return self.role == Role.TUTOR

    @property
    def permissions(self) -> list[str]:
        return sorted(p.value for p in ROLE_PERMISSIONS[self.role])


SYSTEM = Principal(id=0, role=Role.OWNER, full_name="Sistema")


def get_principal(request: Request) -> Principal:
    principal: Principal | None = getattr(request.state, "principal", None)
    if principal is None:
        raise NotAuthenticated()
    return principal


def get_optional_principal(request: Request) -> Principal | None:
    return getattr(request.state, "principal", None)


def require(permission: Permission) -> Callable[[Request], Principal]:
    """Dependencia FastAPI: exige sesión y el permiso indicado."""

    def dependency(request: Request) -> Principal:
        principal = get_principal(request)
        principal.require(permission)
        return principal

    dependency.__name__ = f"require_{permission.value.lower()}"
    dependency.required_permission = permission  # type: ignore[attr-defined]
    return dependency
