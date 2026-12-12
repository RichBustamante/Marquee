"""Password hashing, session tokens and login rate limiting."""

from __future__ import annotations

import secrets
import threading
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from pathlib import Path

import bcrypt
import jwt

COOKIE_NAME = "marquee_session"
JWT_ALG = "HS256"

# Used to equalise timing when a username does not exist.
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    data = password.encode()
    if len(data) > 72:
        bcrypt.checkpw(b"x", _DUMMY_HASH.encode())
        return False
    try:
        return bcrypt.checkpw(data, (password_hash or _DUMMY_HASH).encode()) and bool(password_hash)
    except ValueError:
        return False


def create_token(user_id: int, token_version: int, secret: str, expire_minutes: int) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALG)


def decode_token(token: str, secret: str) -> tuple[int, int] | None:
    """Return ``(user_id, token_version)`` or ``None`` if the token is invalid/expired."""
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALG], options={"require": ["exp"]})
        return int(payload["sub"]), int(payload.get("ver", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None


def resolve_secret_key(configured: str, key_file: str) -> str:
    """Use the configured key, or load/generate a persistent one on disk."""
    if configured:
        return configured
    path = Path(key_file)
    if path.is_file():
        existing = path.read_text().strip()
        if existing:
            return existing
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_urlsafe(48)
    path.write_text(key)
    try:
        path.chmod(0o600)
    except OSError:  # pragma: no cover - e.g. Windows
        pass
    return key


class LoginRateLimiter:
    """Sliding-window limiter for failed logins, keyed by client IP and username."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures.setdefault(key, deque())
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def retry_after(self, *keys: str) -> int:
        """Seconds until another attempt is allowed (0 if allowed now)."""
        now = time.monotonic()
        wait = 0.0
        with self._lock:
            for key in keys:
                q = self._prune(key, now)
                if len(q) >= self.max_attempts:
                    wait = max(wait, self.window - (now - q[0]))
        return int(wait) + (1 if wait else 0)

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                self._prune(key, now).append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)
