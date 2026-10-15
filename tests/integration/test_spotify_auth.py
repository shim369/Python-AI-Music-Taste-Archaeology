from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.database.models import OAuthPending
from music_taste.schemas.spotify import StoredToken
from music_taste.services.spotify.auth import TOKEN_URL, SpotifyAuth
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyLoginError,
    SpotifyRateLimitError,
    SpotifyUnavailableError,
)
from music_taste.services.spotify.pkce import code_challenge
from music_taste.services.spotify.tokens import MemoryTokenStore
from tests.spotify_data import token_json

REDIRECT = "http://127.0.0.1:8501/"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 10, 15, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def store() -> MemoryTokenStore:
    return MemoryTokenStore()


@pytest.fixture
def router() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as r:
        yield r


@pytest.fixture
def auth(clock: Clock, store: MemoryTokenStore, router: respx.MockRouter) -> Iterator[SpotifyAuth]:
    with httpx.Client() as http:
        yield SpotifyAuth(client_id="cid", redirect_uri=REDIRECT, http=http, store=store, now=clock)


def _state_of(url: str) -> str:
    return parse_qs(urlparse(url).query)["state"][0]


def _form(request: httpx.Request) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


def test_login_round_trip_stores_token(
    auth: SpotifyAuth,
    session: Session,
    store: MemoryTokenStore,
    router: respx.MockRouter,
    clock: Clock,
) -> None:
    route = router.post(TOKEN_URL).respond(200, json=token_json())
    url = auth.begin_login(session)
    state = _state_of(url)
    pending = session.get(OAuthPending, state)
    assert pending is not None
    assert parse_qs(urlparse(url).query)["code_challenge"][0] == code_challenge(
        pending.code_verifier
    )

    token = auth.complete_login(session, code="the-code", state=state)

    form = _form(route.calls.last.request)
    assert form == {
        "grant_type": "authorization_code",
        "code": "the-code",
        "redirect_uri": REDIRECT,
        "client_id": "cid",
        "code_verifier": pending.code_verifier,
    }
    assert store.token == token
    assert token.expires_at == clock.now + timedelta(hours=1)
    assert session.get(OAuthPending, state) is None  # single use


def test_unknown_state_is_rejected(auth: SpotifyAuth, session: Session) -> None:
    with pytest.raises(SpotifyLoginError):
        auth.complete_login(session, code="c", state="forged")


def test_state_expires_after_ten_minutes(auth: SpotifyAuth, session: Session, clock: Clock) -> None:
    state = _state_of(auth.begin_login(session))
    clock.now += timedelta(minutes=10)

    with pytest.raises(SpotifyLoginError, match="有効期限"):
        auth.complete_login(session, code="c", state=state)


def test_begin_login_purges_expired_pending_rows(
    auth: SpotifyAuth, session: Session, clock: Clock
) -> None:
    auth.begin_login(session)
    clock.now += timedelta(minutes=11)

    auth.begin_login(session)

    assert len(session.scalars(select(OAuthPending)).all()) == 1


def test_rejected_code_is_a_login_error_without_details(
    auth: SpotifyAuth, session: Session, router: respx.MockRouter
) -> None:
    router.post(TOKEN_URL).respond(
        400, json={"error": "invalid_grant", "error_description": "Invalid authorization code"}
    )
    state = _state_of(auth.begin_login(session))

    with pytest.raises(SpotifyLoginError, match="invalid_grant") as exc:
        auth.complete_login(session, code="secret-code", state=state)

    assert "secret-code" not in str(exc.value)
    assert exc.value.__cause__ is None


def test_access_token_refreshes_when_about_to_expire(
    auth: SpotifyAuth, store: MemoryTokenStore, router: respx.MockRouter, clock: Clock
) -> None:
    store.token = StoredToken(
        access_token="old",
        refresh_token="r-old",
        expires_at=clock.now + timedelta(seconds=30),
        display_name="Me",
    )
    route = router.post(TOKEN_URL).respond(200, json=token_json("new", refresh=None))

    assert auth.access_token() == "new"

    assert _form(route.calls.last.request) == {
        "grant_type": "refresh_token",
        "refresh_token": "r-old",
        "client_id": "cid",
    }
    assert store.token is not None
    assert store.token.refresh_token == "r-old"  # kept when Spotify sends no new one
    assert store.token.display_name == "Me"


def test_refresh_rotates_refresh_token_when_given(
    auth: SpotifyAuth, store: MemoryTokenStore, router: respx.MockRouter, clock: Clock
) -> None:
    store.token = StoredToken(access_token="a", refresh_token="r1", expires_at=clock.now)
    router.post(TOKEN_URL).respond(200, json=token_json("a2", refresh="r2"))

    auth.refresh()

    assert store.token is not None and store.token.refresh_token == "r2"


def test_valid_token_is_used_without_network(
    auth: SpotifyAuth, store: MemoryTokenStore, router: respx.MockRouter, clock: Clock
) -> None:
    store.token = StoredToken(
        access_token="a", refresh_token="r", expires_at=clock.now + timedelta(hours=1)
    )

    assert auth.access_token() == "a"
    assert not router.calls


def test_revoked_refresh_token_logs_out(
    auth: SpotifyAuth, store: MemoryTokenStore, router: respx.MockRouter, clock: Clock
) -> None:
    store.token = StoredToken(access_token="a", refresh_token="r", expires_at=clock.now)
    router.post(TOKEN_URL).respond(400, json={"error": "invalid_grant"})

    with pytest.raises(SpotifyAuthError):
        auth.access_token()

    assert store.token is None


def test_not_logged_in(auth: SpotifyAuth) -> None:
    assert auth.is_connected() is False
    with pytest.raises(SpotifyAuthError):
        auth.access_token()


def test_token_endpoint_outage_and_rate_limit(
    auth: SpotifyAuth, store: MemoryTokenStore, router: respx.MockRouter, clock: Clock
) -> None:
    store.token = StoredToken(access_token="a", refresh_token="r", expires_at=clock.now)
    route = router.post(TOKEN_URL)

    route.side_effect = httpx.ConnectTimeout("timed out")
    with pytest.raises(SpotifyUnavailableError):
        auth.access_token()

    route.side_effect = None
    route.return_value = httpx.Response(503)
    with pytest.raises(SpotifyUnavailableError):
        auth.access_token()

    route.return_value = httpx.Response(429, headers={"Retry-After": "7"})
    with pytest.raises(SpotifyRateLimitError) as exc:
        auth.access_token()
    assert exc.value.retry_after == 7
    assert store.token is not None  # transient failures keep the login


def test_logout_and_display_name(auth: SpotifyAuth, store: MemoryTokenStore, clock: Clock) -> None:
    store.token = StoredToken(access_token="a", refresh_token="r", expires_at=clock.now)

    auth.remember_display_name("Shim")
    assert auth.current() is not None and auth.current().display_name == "Shim"  # type: ignore[union-attr]

    auth.logout()
    assert auth.is_connected() is False
