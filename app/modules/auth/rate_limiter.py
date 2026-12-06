"""Limitador de intentos fallidos de inicio de sesión (en memoria, una instancia)."""

from collections import defaultdict, deque
from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Lock


class LoginRateLimiter:
    def __init__(self, max_attempts: int, window_minutes: int,
                 now: Callable[[], datetime]) -> None:
        self.max_attempts = max_attempts
        self.window = timedelta(minutes=window_minutes)
        self._now = now
        self._failures: dict[str, deque[datetime]] = defaultdict(deque)
        self._lock = Lock()

    @staticmethod
    def _keys(email: str, ip: str | None) -> list[str]:
        keys = [f"email:{email.strip().lower()}"]
        if ip:
            keys.append(f"ip:{ip}")
        return keys

    def _prune(self, key: str) -> deque[datetime]:
        q = self._failures[key]
        limit = self._now() - self.window
        while q and q[0] < limit:
            q.popleft()
        return q

    def is_blocked(self, email: str, ip: str | None) -> bool:
        with self._lock:
            return any(len(self._prune(k)) >= self.max_attempts for k in self._keys(email, ip))

    def register_failure(self, email: str, ip: str | None) -> None:
        with self._lock:
            for k in self._keys(email, ip):
                self._prune(k).append(self._now())

    def reset(self, email: str, ip: str | None) -> None:
        with self._lock:
            for k in self._keys(email, ip):
                self._failures.pop(k, None)
