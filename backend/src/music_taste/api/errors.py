"""Service errors as JSON: `{"detail": <message for the user>, "code": <stable id>}`."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from music_taste.api.deps import DatabaseNotConfiguredError
from music_taste.services.library.service import (
    DuplicateTrackError,
    LibraryError,
    NotFoundError,
    TagConflictError,
)
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyError,
    SpotifyLoginError,
    SpotifyNotConfiguredError,
    SpotifyRateLimitError,
)


def error_response(
    status: int, code: str, detail: str, headers: dict[str, str] | None = None, **extra: object
) -> JSONResponse:
    return JSONResponse({"detail": detail, "code": code, **extra}, status, headers=headers)


def _library_error(_request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, DuplicateTrackError):
        return error_response(
            409, "duplicate_track", str(exc), existing_track_id=exc.existing_track_id
        )
    if isinstance(exc, NotFoundError):
        return error_response(404, "not_found", str(exc))
    if isinstance(exc, TagConflictError):
        return error_response(409, "tag_conflict", str(exc))
    return error_response(400, "library_error", str(exc))


def _spotify_error(_request: Request, exc: Exception) -> JSONResponse:
    message = str(exc)
    if isinstance(exc, SpotifyNotConfiguredError):
        return error_response(503, "spotify_not_configured", message)
    if isinstance(exc, SpotifyAuthError):
        # 403, not 401: the user is signed in to this app; only the Spotify link is missing.
        return error_response(403, "spotify_login_required", message)
    if isinstance(exc, SpotifyLoginError):
        return error_response(400, "spotify_login_failed", message)
    if isinstance(exc, SpotifyRateLimitError):
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        return error_response(429, "spotify_rate_limited", message, headers)
    return error_response(502, "spotify_unavailable", message)


def _database_not_configured(_request: Request, exc: Exception) -> JSONResponse:
    return error_response(503, "database_not_configured", str(exc))


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DatabaseNotConfiguredError, _database_not_configured)
    app.add_exception_handler(LibraryError, _library_error)
    app.add_exception_handler(SpotifyError, _spotify_error)
