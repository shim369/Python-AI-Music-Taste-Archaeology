"""Translate a 429 response into SpotifyRateLimitError."""

from __future__ import annotations

from typing import Any

import httpx

from music_taste.services.spotify.errors import SpotifyRateLimitError

QUOTA_EXCEEDED = "QUOTA_EXCEEDED"


def rate_limit_error(response: httpx.Response) -> SpotifyRateLimitError:
    """Uses `Retry-After` when present; `QUOTA_EXCEEDED` marks the developer-account quota."""
    return SpotifyRateLimitError(
        _retry_after(response), quota_exceeded=_reason(response) == QUOTA_EXCEEDED
    )


def _retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("Retry-After", "").strip()
    return int(value) if value.isdigit() else None


def _reason(response: httpx.Response) -> str | None:
    try:
        body: Any = response.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    error = body.get("error")
    candidates = [body.get("reason")]
    if isinstance(error, dict):
        candidates.append(error.get("reason"))
    return next((c for c in candidates if isinstance(c, str)), None)
