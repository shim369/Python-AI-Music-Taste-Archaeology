from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from music_taste.config import Settings
from music_taste.database.models import LoginFailure, LoginSession
from music_taste.security import (
    LoginLockedError,
    LoginNotConfiguredError,
    LoginService,
    hash_password,
)
from music_taste.security.login import FAILURE_WINDOW, MAX_FAILURES

PASSWORD = "a long test password"


@lru_cache
def password_hash() -> str:
    return hash_password(PASSWORD)


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("MUSIC_TASTE_LOGIN_USERNAME", "shim")
    monkeypatch.setenv("MUSIC_TASTE_LOGIN_PASSWORD_HASH", password_hash())
    monkeypatch.setenv("MUSIC_TASTE_SESSION_TTL_HOURS", "24")
    return Settings()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def service(session: Session, settings: Settings, clock: Clock) -> LoginService:
    return LoginService(session, settings, now=clock)


def test_correct_credentials_create_a_session(session: Session, service: LoginService) -> None:
    token = service.sign_in("shim", PASSWORD)

    assert token is not None
    assert service.is_signed_in(token) is True
    stored = session.scalars(select(LoginSession.token_hash)).all()
    assert stored and token not in stored  # only the hash is kept


@pytest.mark.parametrize(("user", "password"), [("shim", "wrong"), ("someone", PASSWORD)])
def test_wrong_credentials_are_refused_and_recorded(
    session: Session, service: LoginService, user: str, password: str
) -> None:
    assert service.sign_in(user, password) is None

    assert session.scalar(select(func.count()).select_from(LoginFailure)) == 1


def test_unknown_or_missing_token_is_not_signed_in(service: LoginService) -> None:
    assert service.is_signed_in(None) is False
    assert service.is_signed_in("made-up") is False


def test_session_expires(service: LoginService, clock: Clock) -> None:
    token = service.sign_in("shim", PASSWORD)

    clock.now += timedelta(hours=24)

    assert service.is_signed_in(token) is False


def test_sign_out_ends_the_session(service: LoginService) -> None:
    token = service.sign_in("shim", PASSWORD)

    service.sign_out(token)

    assert service.is_signed_in(token) is False


def test_repeated_failures_lock_sign_in_for_a_while(service: LoginService, clock: Clock) -> None:
    for _ in range(MAX_FAILURES):
        assert service.sign_in("shim", "wrong") is None
        clock.now += timedelta(seconds=10)

    with pytest.raises(LoginLockedError) as locked:
        service.sign_in("shim", PASSWORD)  # even the right password waits
    assert timedelta(0) < locked.value.retry_after <= FAILURE_WINDOW

    clock.now += FAILURE_WINDOW
    assert service.sign_in("shim", PASSWORD) is not None


def test_success_resets_the_failure_count(session: Session, service: LoginService) -> None:
    for _ in range(MAX_FAILURES - 1):
        service.sign_in("shim", "wrong")

    assert service.sign_in("shim", PASSWORD) is not None
    assert session.scalar(select(func.count()).select_from(LoginFailure)) == 0


def test_not_configured(session: Session) -> None:
    service = LoginService(session, Settings())

    with pytest.raises(LoginNotConfiguredError):
        service.sign_in("shim", PASSWORD)
    assert service.is_signed_in("anything") is False
