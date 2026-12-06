from datetime import datetime

import pytest

from app.core.audit import InMemoryAuditLogger
from app.core.exceptions import BusinessRuleViolation, NotAuthenticated, TooManyAttempts
from app.core.security.jwt import JwtService
from app.core.security.passwords import PasswordHasher
from app.core.security.rbac import Role
from app.modules.auth.rate_limiter import LoginRateLimiter
from app.modules.auth.services import AuthService
from app.modules.users.services import UserService
from tests.fakes.users import FastHasher, InMemoryUserRepository, make_user

NOW = datetime(2026, 5, 10, 12, 0, 0)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def env():  # type: ignore[no-untyped-def]
    repo = InMemoryUserRepository()
    clock = Clock()
    users = UserService(repo, FastHasher(), InMemoryAuditLogger(), now=clock)  # type: ignore[arg-type]
    limiter = LoginRateLimiter(max_attempts=5, window_minutes=15, now=clock)
    auth = AuthService(users, JwtService("x" * 32, 8), limiter)
    user = make_user(repo, Role.TUTOR, email="ana@example.com", password="secreto123!")
    return auth, repo, user, clock


def test_login_ok_returns_token_and_principal(env) -> None:  # type: ignore[no-untyped-def]
    auth, _, user, _ = env
    result = auth.login("ANA@example.com ", "secreto123!", ip="1.1.1.1")
    principal = auth.authenticate(result.token)
    assert principal is not None
    assert principal.id == user.id
    assert principal.role == Role.TUTOR
    assert user.last_login_at == NOW


def test_invalid_credentials_generic_message(env) -> None:  # type: ignore[no-untyped-def]
    auth, *_ = env
    with pytest.raises(NotAuthenticated) as exc:
        auth.login("ana@example.com", "mala", ip="1.1.1.1")
    assert "Correo o contraseña incorrectos" in exc.value.message
    with pytest.raises(NotAuthenticated) as exc2:
        auth.login("nadie@example.com", "mala", ip="1.1.1.1")
    assert exc2.value.message == exc.value.message


def test_inactive_user_rejected(env) -> None:  # type: ignore[no-untyped-def]
    auth, _, user, _ = env
    user.deactivate()
    with pytest.raises(NotAuthenticated):
        auth.login("ana@example.com", "secreto123!", ip="1.1.1.1")


def test_lockout_after_five_failures(env) -> None:  # type: ignore[no-untyped-def]
    auth, *_ = env
    for _ in range(5):
        with pytest.raises(NotAuthenticated):
            auth.login("ana@example.com", "mala", ip="1.1.1.1")
    with pytest.raises(TooManyAttempts):
        auth.login("ana@example.com", "secreto123!", ip="1.1.1.1")


def test_lockout_expires_after_window(env) -> None:  # type: ignore[no-untyped-def]
    from datetime import timedelta
    auth, _, _, clock = env
    for _ in range(5):
        with pytest.raises(NotAuthenticated):
            auth.login("ana@example.com", "mala", ip="1.1.1.1")
    clock.now = NOW + timedelta(minutes=16)
    assert auth.login("ana@example.com", "secreto123!", ip="1.1.1.1").token


def test_token_invalidated_when_credentials_version_changes(env) -> None:  # type: ignore[no-untyped-def]
    auth, _, user, _ = env
    token = auth.login("ana@example.com", "secreto123!", ip="1.1.1.1").token
    user.bump_credentials()
    assert auth.authenticate(token) is None


def test_token_invalid_for_deactivated_user(env) -> None:  # type: ignore[no-untyped-def]
    auth, _, user, _ = env
    token = auth.login("ana@example.com", "secreto123!", ip="1.1.1.1").token
    user.is_active = False
    assert auth.authenticate(token) is None


def test_tampered_token_rejected(env) -> None:  # type: ignore[no-untyped-def]
    auth, *_ = env
    assert auth.authenticate("abc.def.ghi") is None


def test_change_password_min_length_and_new_token(env) -> None:  # type: ignore[no-untyped-def]
    auth, _, user, _ = env
    old = auth.login("ana@example.com", "secreto123!", ip="1.1.1.1").token
    with pytest.raises(BusinessRuleViolation):
        auth.change_password(user.id, "secreto123!", "corta")
    new_token = auth.change_password(user.id, "secreto123!", "nuevaClave2026")
    assert auth.authenticate(old) is None
    assert auth.authenticate(new_token) is not None
    assert user.must_change_password is False


def test_change_password_wrong_current(env) -> None:  # type: ignore[no-untyped-def]
    auth, _, user, _ = env
    with pytest.raises(BusinessRuleViolation):
        auth.change_password(user.id, "incorrecta", "nuevaClave2026")


def test_argon2_hasher_roundtrip() -> None:
    hasher = PasswordHasher()
    h = hasher.hash("secreto123!")
    assert h.startswith("$argon2id$")
    assert hasher.verify(h, "secreto123!")
    assert not hasher.verify(h, "otra")
    assert not hasher.verify("no-es-hash", "otra")
