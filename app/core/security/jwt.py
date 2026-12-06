"""Emisión y validación de JWT de acceso (HS256)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt


@dataclass(frozen=True)
class TokenClaims:
    user_id: int
    role: str
    credentials_version: int


class JwtService:
    ALGORITHM = "HS256"

    def __init__(self, secret_key: str, expires_hours: int = 8) -> None:
        self._secret = secret_key
        self._expires = timedelta(hours=expires_hours)

    def issue(self, user_id: int, role: str, credentials_version: int,
              now: datetime | None = None) -> str:
        now = now or datetime.now(UTC)
        payload = {"sub": str(user_id), "role": role, "ver": credentials_version,
                   "iat": int(now.timestamp()), "exp": int((now + self._expires).timestamp())}
        return jwt.encode(payload, self._secret, algorithm=self.ALGORITHM)

    def decode(self, token: str) -> TokenClaims | None:
        try:
            data = jwt.decode(token, self._secret, algorithms=[self.ALGORITHM],
                              options={"require": ["sub", "exp", "ver"]})
            return TokenClaims(user_id=int(data["sub"]), role=str(data.get("role", "")),
                               credentials_version=int(data["ver"]))
        except (jwt.PyJWTError, ValueError, KeyError):
            return None
