"""Errors raised by the Spotify integration.

Messages are written for the UI and never include tokens, codes or request bodies.
"""

from __future__ import annotations


class SpotifyError(Exception):
    pass


class SpotifyNotConfiguredError(SpotifyError):
    def __init__(self) -> None:
        super().__init__(
            "Spotify の Client ID が設定されていません。.env に MUSIC_TASTE_SPOTIFY_CLIENT_ID を"
            "設定してください。"
        )


class SpotifyAuthError(SpotifyError):
    """The user must log in again (no token, refresh failed, or access revoked)."""


class SpotifyLoginError(SpotifyError):
    """The OAuth callback could not be completed (bad or expired state, denied consent)."""


class SpotifyRateLimitError(SpotifyError):
    def __init__(self, retry_after: int | None, *, quota_exceeded: bool) -> None:
        self.retry_after = retry_after
        self.quota_exceeded = quota_exceeded
        if quota_exceeded:
            message = "Spotify API の利用上限に達しました。時間をおいて再度お試しください。"
        else:
            message = "Spotify API へのリクエストが多すぎます。"
        if retry_after is not None:
            message += f"（約{retry_after}秒後に再試行できます）"
        super().__init__(message)


class SpotifyUnavailableError(SpotifyError):
    """Network failure, timeout or a 5xx response after retrying."""


class SpotifyRequestError(SpotifyError):
    """Any other 4xx response (e.g. an endpoint that is no longer available)."""

    def __init__(self, status: int, message: str) -> None:
        self.status = status
        super().__init__(f"Spotify API エラー（{status}）: {message}")


class SpotifyResponseError(SpotifyError):
    """A successful response whose body does not match what the app expects."""

    def __init__(self) -> None:
        super().__init__(
            "Spotify の応答を解釈できませんでした。API の仕様が変わった可能性があります。"
        )
