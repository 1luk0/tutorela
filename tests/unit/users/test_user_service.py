from datetime import datetime

import pytest
from pydantic import ValidationError

from app.core.audit import InMemoryAuditLogger
from app.core.exceptions import BusinessRuleViolation, Conflict, PermissionDenied
from app.core.security.rbac import Principal, Role
from app.modules.users.schemas import UserCreate, UserUpdate
from app.modules.users.services import UserService
from tests.fakes.users import FastHasher, InMemoryUserRepository, make_user

OWNER = Principal(id=1, role=Role.OWNER, full_name="Dueña")
ACCOUNTANT = Principal(id=2, role=Role.ACCOUNTANT, full_name="Luis")
TUTOR = Principal(id=3, role=Role.TUTOR, full_name="Ana")


@pytest.fixture
def env():  # type: ignore[no-untyped-def]
    repo = InMemoryUserRepository()
    audit = InMemoryAuditLogger()
    svc = UserService(repo, FastHasher(), audit, now=lambda: datetime(2026, 5, 1),  # type: ignore[arg-type]
                      password_generator=lambda: "TempPass123")
    return svc, repo, audit


def _data(**kw: object) -> UserCreate:
    base = {"role": Role.TUTOR, "full_name": "Ana  María Pérez", "document_number": "1.020.304",
            "email": "Ana@Example.com", "phone": "300 123 4567"}
    base.update(kw)
    return UserCreate(**base)  # type: ignore[arg-type]


def test_owner_creates_tutor_with_temporary_password(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, audit = env
    result = svc.create(OWNER, _data())
    assert result.temporary_password == "TempPass123"
    assert result.user.full_name == "Ana María Pérez"
    assert result.user.document_number == "1020304"
    assert result.user.email == "ana@example.com"
    assert result.user.must_change_password is True
    assert audit.entries[-1]["action"] == "USER_CREATED"


def test_owner_can_create_accountant(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    assert svc.create(OWNER, _data(role=Role.ACCOUNTANT)).user.role == Role.ACCOUNTANT


def test_cannot_create_owner(env) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValidationError):
        _data(role=Role.OWNER)


@pytest.mark.parametrize("actor", [ACCOUNTANT, TUTOR])
def test_only_owner_creates_users(env, actor) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    with pytest.raises(PermissionDenied):
        svc.create(actor, _data())


def test_duplicate_document_rejected(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    svc.create(OWNER, _data())
    with pytest.raises(Conflict) as exc:
        svc.create(OWNER, _data(email="otro@example.com"))
    assert exc.value.code == "DUPLICATE_DOCUMENT"


def test_duplicate_email_rejected(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    svc.create(OWNER, _data())
    with pytest.raises(Conflict) as exc:
        svc.create(OWNER, _data(document_number="99999999"))
    assert exc.value.code == "DUPLICATE_EMAIL"


@pytest.mark.parametrize(("field", "value"), [
    ("document_number", "12ab"), ("document_number", "123"), ("phone", "abc"),
    ("email", "no-es-correo"), ("full_name", "A"),
])
def test_invalid_input(field: str, value: str) -> None:
    with pytest.raises(ValidationError):
        _data(**{field: value})


def test_deactivate_bumps_credentials(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    user = make_user(repo)
    version = user.credentials_version
    dto = svc.deactivate(OWNER, user.id)
    assert dto.is_active is False
    assert user.credentials_version == version + 1


def test_cannot_deactivate_owner(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    owner = make_user(repo, role=Role.OWNER)
    with pytest.raises(BusinessRuleViolation):
        svc.deactivate(OWNER, owner.id)


def test_activate(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    user = make_user(repo, active=False)
    assert svc.activate(OWNER, user.id).is_active is True


def test_update_contact(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, audit = env
    user = make_user(repo)
    dto = svc.update_contact(OWNER, user.id, UserUpdate(phone="3109998877",
                                                        email="nuevo@example.com"))
    assert dto.phone == "3109998877" and dto.email == "nuevo@example.com"
    assert audit.entries[-1]["before"]["phone"] == "3001234567"


def test_reset_password_forces_change(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    user = make_user(repo)
    temp = svc.reset_password(OWNER, user.id)
    assert user.password_hash == "h$" + temp
    assert user.must_change_password is True


def test_accountant_lists_only_tutors(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    make_user(repo, Role.TUTOR, name="Ana")
    make_user(repo, Role.ACCOUNTANT, name="Luis")
    assert {u.role for u in svc.list(ACCOUNTANT)} == {Role.TUTOR}
    assert {u.role for u in svc.list(OWNER)} == {Role.TUTOR, Role.ACCOUNTANT}


def test_tutor_cannot_list_users(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    with pytest.raises(PermissionDenied):
        svc.list(TUTOR)


def test_ensure_active_tutors(env) -> None:  # type: ignore[no-untyped-def]
    svc, repo, _ = env
    tutor = make_user(repo, Role.TUTOR)
    acc = make_user(repo, Role.ACCOUNTANT)
    svc.ensure_active_tutors([tutor.id])
    with pytest.raises(BusinessRuleViolation):
        svc.ensure_active_tutors([acc.id])
    tutor.is_active = False
    with pytest.raises(BusinessRuleViolation):
        svc.ensure_active_tutors([tutor.id])


def test_create_owner_only_once(env) -> None:  # type: ignore[no-untyped-def]
    svc, *_ = env
    svc.create_owner("Dueña", "1000000000", "d@example.com", "3000000000", "ClaveSegura1")
    with pytest.raises(Conflict):
        svc.create_owner("Otra", "1000000001", "o@example.com", "3000000000", "ClaveSegura1")


def test_reset_owner_password_by_cli(env) -> None:  # type: ignore[no-untyped-def]
    from app.core.exceptions import NotFound

    svc, repo, audit = env
    owner = svc.create_owner("Dueña Demo", "1000000000", " Duena@Example.com ", "3000000000",
                             "ClaveInicial1")
    assert owner.email == "duena@example.com"
    svc.reset_owner_password("DUENA@example.com", "ClaveNueva123")
    user = repo.get_by_email("duena@example.com")
    assert user.password_hash == "h$ClaveNueva123" and user.must_change_password is False
    assert audit.entries[-1]["action"] == "PASSWORD_RESET_CLI"
    with pytest.raises(BusinessRuleViolation):
        svc.reset_owner_password("duena@example.com", "corta")
    with pytest.raises(NotFound):
        svc.reset_owner_password("otra@example.com", "ClaveNueva123")
