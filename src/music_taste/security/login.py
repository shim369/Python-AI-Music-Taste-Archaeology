"""Single-user sign-in for the web API.

The user name and password hash come from settings. A successful sign-in creates a
random session token; the browser keeps it in an HttpOnly cookie and the database
keeps only its SHA-256, so a leaked database does not let anyone sign in. After
`MAX_FAILURES` wrong attempts within `FAILURE_WINDOW`, sign-in is refused until the
window has passed.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from music_taste.config import Settings
from music_taste.database.base import utc_now
from music_taste.database.models import LoginFailure, LoginSession
from music_taste.security.passwords import dummy_verify, verify_password

MAX_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=15)


class LoginNotConfiguredError(RuntimeError):
    def __init__(self) -> None:
        super().__init__(
            "Login is not configured: set MUSIC_TASTE_LOGIN_USERNAME and "
            "MUSIC_TASTE_LOGIN_PASSWORD_HASH (`music-taste hash-password`)."
        )


class LoginLockedError(Exception):
    def __init__(self, retry_after: timedelta) -> None:
        super().__init__("too many failed sign-in attempts")
        self.retry_after = retry_after


class LoginService:
    def __init__(
        self, session: Session, settings: Settings, now: Callable[[], datetime] = utc_now
    ) -> None:
        self._session = session
        self._settings = settings
        self._now = now

    def sign_in(self, username: str, password: str) -> str | None:
        """A new session token, or None for wrong credentials. The caller commits."""
        password_hash = self._settings.login_password_hash
        if not self._settings.login_enabled or password_hash is None:
            raise LoginNotConfiguredError()
        now = self._now()
        self._check_lockout(now)

        expected_user = self._settings.login_username or ""
        user_ok = hmac.compare_digest(username.encode("utf-8"), expected_user.encode("utf-8"))
        if user_ok:
            password_ok = verify_password(password, password_hash.get_secret_value())
        else:
            dummy_verify(password)
            password_ok = False
        if not password_ok:
            self._session.add(LoginFailure(occurred_at=now))
            self._session.flush()
            return None

        self._session.execute(delete(LoginFailure))
        self._session.execute(delete(LoginSession).where(LoginSession.expires_at <= now))
        token = secrets.token_urlsafe(32)
        self._session.add(
            LoginSession(
                token_hash=_hash(token),
                created_at=now,
                expires_at=now + timedelta(hours=self._settings.session_ttl_hours),
            )
        )
        self._session.flush()
        return token

    def is_signed_in(self, token: str | None) -> bool:
        if not token or not self._settings.login_enabled:
            return False
        row = self._session.get(LoginSession, _hash(token))
        return row is not None and row.expires_at > self._now()

    def sign_out(self, token: str | None) -> None:
        if token:
            self._session.execute(
                delete(LoginSession).where(LoginSession.token_hash == _hash(token))
            )
            self._session.flush()

    def _check_lockout(self, now: datetime) -> None:
        since = now - FAILURE_WINDOW
        self._session.execute(delete(LoginFailure).where(LoginFailure.occurred_at <= since))
        count, oldest = self._session.execute(
            select(func.count(), func.min(LoginFailure.occurred_at))
        ).one()
        if count >= MAX_FAILURES and oldest is not None:
            raise LoginLockedError(retry_after=oldest + FAILURE_WINDOW - now)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
