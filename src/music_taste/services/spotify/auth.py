"""Authorization Code with PKCE: login, token exchange, refresh and logout.

Streamlit starts a new session when Spotify redirects back, so the verifier is kept
in the `oauth_pending` table keyed by `state` instead of in `st.session_state`
(design §1.4, risk R6).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import httpx
from pydantic import ValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session

from music_taste.database.base import utc_now
from music_taste.database.models import OAuthPending
from music_taste.schemas.spotify import StoredToken, TokenResponse
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyLoginError,
    SpotifyResponseError,
    SpotifyUnavailableError,
)
from music_taste.services.spotify.pkce import authorize_url, new_code_verifier, new_state
from music_taste.services.spotify.ratelimit import rate_limit_error
from music_taste.services.spotify.tokens import TokenStore

TOKEN_URL = "https://accounts.spotify.com/api/token"  # noqa: S105 (an endpoint, not a secret)
PENDING_TTL = timedelta(minutes=10)
# Refresh slightly early so a token does not expire between the check and the request.
REFRESH_MARGIN = timedelta(seconds=60)


class _TokenRejectedError(Exception):
    def __init__(self, status: int, error: str) -> None:
        super().__init__(f"{status} {error}")
        self.status = status
        self.error = error


class SpotifyAuth:
    def __init__(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        http: httpx.Client,
        store: TokenStore,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._client_id = client_id
        self._redirect_uri = redirect_uri
        self._http = http
        self._store = store
        self._now = now

    # Login ----------------------------------------------------------------

    def begin_login(self, session: Session) -> str:
        """Store a fresh state/verifier pair and return the Spotify consent URL."""
        now = self._now()
        session.execute(delete(OAuthPending).where(OAuthPending.expires_at <= now))
        state, verifier = new_state(), new_code_verifier()
        session.add(
            OAuthPending(
                state=state, code_verifier=verifier, created_at=now, expires_at=now + PENDING_TTL
            )
        )
        session.flush()
        return authorize_url(
            client_id=self._client_id,
            redirect_uri=self._redirect_uri,
            state=state,
            verifier=verifier,
        )

    def complete_login(self, session: Session, *, code: str, state: str) -> StoredToken:
        """Exchange the authorization code. Each state can be used once."""
        pending = session.get(OAuthPending, state)
        if pending is None:
            raise SpotifyLoginError(
                "ログイン要求が見つかりません。もう一度 Spotify でログインしてください。"
            )
        verifier, expires_at = pending.code_verifier, pending.expires_at
        session.delete(pending)
        session.flush()
        if expires_at <= self._now():
            raise SpotifyLoginError(
                "ログインの有効期限（10分）が切れました。もう一度ログインしてください。"
            )

        try:
            response = self._post_token(
                {
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self._redirect_uri,
                    "client_id": self._client_id,
                    "code_verifier": verifier,
                }
            )
        except _TokenRejectedError as e:
            raise SpotifyLoginError(f"Spotify がログインを拒否しました（{e.error}）。") from None
        if response.refresh_token is None:
            raise SpotifyLoginError("Spotify からリフレッシュトークンが返されませんでした。")

        token = StoredToken(
            access_token=response.access_token,
            refresh_token=response.refresh_token,
            expires_at=self._now() + timedelta(seconds=response.expires_in),
            scope=response.scope,
        )
        self._store.save(token)
        return token

    # Tokens ---------------------------------------------------------------

    def current(self) -> StoredToken | None:
        return self._store.load()

    def is_connected(self) -> bool:
        return self._store.load() is not None

    def access_token(self) -> str:
        token = self._store.load()
        if token is None:
            raise SpotifyAuthError("Spotify にログインしていません。")
        if token.expires_at - REFRESH_MARGIN <= self._now():
            token = self._refresh(token)
        return token.access_token

    def refresh(self) -> StoredToken:
        token = self._store.load()
        if token is None:
            raise SpotifyAuthError("Spotify にログインしていません。")
        return self._refresh(token)

    def remember_display_name(self, display_name: str | None) -> None:
        token = self._store.load()
        if token is not None:
            self._store.save(token.model_copy(update={"display_name": display_name}))

    def logout(self) -> None:
        self._store.clear()

    # Helpers --------------------------------------------------------------

    def _refresh(self, token: StoredToken) -> StoredToken:
        try:
            response = self._post_token(
                {
                    "grant_type": "refresh_token",
                    "refresh_token": token.refresh_token,
                    "client_id": self._client_id,
                }
            )
        except _TokenRejectedError:
            # Revoked or expired refresh token: forget it so the UI offers a fresh login.
            self._store.clear()
            raise SpotifyAuthError(
                "Spotify の認証が無効になりました。もう一度ログインしてください。"
            ) from None
        refreshed = StoredToken(
            access_token=response.access_token,
            # Spotify may omit a new refresh token; the previous one then stays valid.
            refresh_token=response.refresh_token or token.refresh_token,
            expires_at=self._now() + timedelta(seconds=response.expires_in),
            scope=response.scope or token.scope,
            display_name=token.display_name,
        )
        self._store.save(refreshed)
        return refreshed

    def _post_token(self, form: dict[str, str]) -> TokenResponse:
        try:
            response = self._http.post(TOKEN_URL, data=form)
        except httpx.TransportError:
            # `from None`: the chained httpx error is not needed and the form holds secrets.
            raise SpotifyUnavailableError(
                "Spotify の認証サーバーに接続できませんでした。"
            ) from None
        if response.status_code == 429:
            raise rate_limit_error(response)
        if response.status_code >= 500:
            raise SpotifyUnavailableError(
                f"Spotify の認証サーバーが一時的に利用できません（{response.status_code}）。"
            )
        if response.status_code != 200:
            raise _TokenRejectedError(response.status_code, _oauth_error_code(response))
        try:
            return TokenResponse.model_validate_json(response.content)
        except ValidationError:
            raise SpotifyResponseError() from None


def _oauth_error_code(response: httpx.Response) -> str:
    """The `error` field of an OAuth error body (e.g. "invalid_grant"); never the description."""
    try:
        body: Any = response.json()
    except ValueError:
        return "unknown_error"
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, str) and error.isascii() and len(error) <= 64 else "unknown"
