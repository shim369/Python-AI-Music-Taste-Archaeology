"""Errors raised by the Gemini integration.

Messages are written for the UI and never include the API key or the response body.
"""

from __future__ import annotations


class GeminiError(Exception):
    code = "gemini_unavailable"
    http_status = 502


class GeminiNotConfiguredError(GeminiError):
    code = "gemini_not_configured"
    http_status = 503

    def __init__(self) -> None:
        super().__init__(
            "Gemini がまだ設定されていません。環境変数 MUSIC_TASTE_GEMINI_API_KEY と "
            "MUSIC_TASTE_GEMINI_MODEL を設定してください。"
        )


class NamesUnreadError(GeminiError):
    """Without the names of all songs, nobody can tell whether a text contains one."""

    code = "names_unread"
    http_status = 503

    def __init__(self) -> None:
        super().__init__(
            "Spotify から曲名を読めないため、いまは Gemini に送れません。Spotify の画面で"
            "接続を確かめてください。"
        )


class GeminiRejectedError(GeminiError):
    """The key or the model name was not accepted; retrying does not help."""

    code = "gemini_rejected"


class GeminiRateLimitError(GeminiError):
    code = "gemini_rate_limited"
    http_status = 429


class GeminiUnavailableError(GeminiError):
    """Network failure, timeout or a 5xx response."""


class GeminiResponseError(GeminiError):
    """A successful response that does not hold usable hypotheses."""

    code = "gemini_bad_response"
