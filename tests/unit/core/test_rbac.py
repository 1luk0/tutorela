import pytest

from app.core.exceptions import PermissionDenied
from app.core.security.rbac import ROLE_PERMISSIONS, Permission, Principal, Role, has_permission


def test_owner_inherits_all_accountant_permissions() -> None:
    assert ROLE_PERMISSIONS[Role.ACCOUNTANT] <= ROLE_PERMISSIONS[Role.OWNER]


def test_owner_has_exclusive_permissions() -> None:
    exclusive = {Permission.MANAGE_USERS, Permission.MARK_INVOICE_PAID,
                 Permission.MANAGE_SETTINGS, Permission.VIEW_DASHBOARD,
                 Permission.MANAGE_PACKAGES, Permission.MANAGE_CLIENTS}
    assert exclusive <= ROLE_PERMISSIONS[Role.OWNER]
    assert not exclusive & ROLE_PERMISSIONS[Role.ACCOUNTANT]


def test_tutor_has_no_administrative_permissions() -> None:
    admin = ROLE_PERMISSIONS[Role.OWNER] - {Permission.VIEW_CUTS}
    assert not admin & ROLE_PERMISSIONS[Role.TUTOR]
    assert has_permission(Role.TUTOR, Permission.REGISTER_SESSIONS)


def test_accountant_cannot_register_sessions() -> None:
    assert not has_permission(Role.ACCOUNTANT, Permission.REGISTER_SESSIONS)


def test_principal_require() -> None:
    p = Principal(id=1, role=Role.ACCOUNTANT, full_name="Luis")
    p.require(Permission.AUDIT_SESSIONS)
    with pytest.raises(PermissionDenied):
        p.require(Permission.MARK_INVOICE_PAID)
