"""Autenticación: login, validación de sesión y cambio de contraseña (research.md R-04)."""

from dataclasses import dataclass

from app.core.exceptions import NotAuthenticated, TooManyAttempts
from app.core.security.jwt import JwtService
from app.core.security.rbac import Principal
from app.modules.auth.rate_limiter import LoginRateLimiter
from app.modules.users.services import UserService

INVALID_CREDENTIALS = "Correo o contraseña incorrectos, o la cuenta está inactiva."


@dataclass(frozen=True)
class LoginResult:
    token: str
    principal: Principal


class AuthService:
    def __init__(self, users: UserService, jwt: JwtService, limiter: LoginRateLimiter) -> None:
        self._users = users
        self._jwt = jwt
        self._limiter = limiter

    def login(self, email: str, password: str, ip: str | None) -> LoginResult:
        email = (email or "").strip().lower()
        if self._limiter.is_blocked(email, ip):
            raise TooManyAttempts("Demasiados intentos fallidos. Espera 15 minutos e inténtalo "
                                  "de nuevo.")
        record = self._users.verify_credentials(email, password or "")
        if record is None or not record.is_active:
            self._limiter.register_failure(email, ip)
            raise NotAuthenticated(INVALID_CREDENTIALS)
        self._limiter.reset(email, ip)
        self._users.record_login(record.id)
        token = self._jwt.issue(record.id, record.role.value, record.credentials_version)
        return LoginResult(token=token, principal=Principal(
            id=record.id, role=record.role, full_name=record.full_name,
            must_change_password=record.must_change_password))

    def authenticate(self, token: str | None) -> Principal | None:
        """Devuelve el usuario de la sesión o None si el token no es válido o fue revocado."""
        if not token:
            return None
        claims = self._jwt.decode(token)
        if claims is None:
            return None
        record = self._users.auth_record(claims.user_id)
        if record is None or not record.is_active \
                or record.credentials_version != claims.credentials_version:
            return None
        return Principal(id=record.id, role=record.role, full_name=record.full_name,
                         must_change_password=record.must_change_password)

    def change_password(self, user_id: int, current: str, new: str) -> str:
        """Cambia la contraseña e invalida las sesiones anteriores. Devuelve un token nuevo."""
        record = self._users.change_own_password(user_id, current, new)
        return self._jwt.issue(record.id, record.role.value, record.credentials_version)
