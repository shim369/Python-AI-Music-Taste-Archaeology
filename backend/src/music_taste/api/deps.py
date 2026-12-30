"""Request-scoped resources for the web API."""

from __future__ import annotations

import time
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from music_taste.config import Settings, get_settings
from music_taste.database import build_engine, build_session_factory, session_scope
from music_taste.database.migrate import upgrade_to_head
from music_taste.security import LoginService
from music_taste.services.spotify.copies import missing_copies, refresh_copies
from music_taste.services.spotify.errors import SpotifyError, SpotifyRateLimitError
from music_taste.services.spotify.factory import open_spotify

SESSION_COOKIE = "mt_session"
# After a failure Spotify is left alone for a while, so that pages stay quick.
PAUSE_SECONDS = 60
_paused_until = 0.0


class DatabaseNotConfiguredError(Exception):
    """Deployed on Vercel without a hosted database."""

    def __init__(self) -> None:
        super().__init__(
            "データベースがまだつながっていません。Vercel に DATABASE_URL を設定して、"
            "もう一度デプロイしてください。"
        )


@lru_cache
def get_engine() -> Engine:
    # The local SQLite file is migrated on first use. A hosted database is migrated once
    # per deploy by the Vercel build (`music-taste migrate --hosted`), not per request.
    settings = get_settings()
    if settings.database_missing:
        raise DatabaseNotConfiguredError
    url = settings.resolved_database_url
    if settings.should_auto_migrate:
        upgrade_to_head(url)
    return build_engine(url)


def db_session() -> Iterator[Session]:
    with session_scope(build_session_factory(get_engine())) as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[Session, Depends(db_session)]


def require_login(request: Request, session: SessionDep, settings: SettingsDep) -> None:
    """Every route except sign-in and the health check depends on this."""
    token = request.cookies.get(SESSION_COOKIE)
    if not LoginService(session, settings).is_signed_in(token):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="ログインしてください。")


def read_names(session: Session, settings: Settings) -> str | None:
    """Reads the names of Spotify songs again where the day's copy is missing or expired.

    Returns why it failed. The pages work without: they show what they have.
    """
    global _paused_until
    if not settings.spotify_enabled or not missing_copies(session):
        return None
    try:
        with open_spotify(settings, session) as spotify:
            if spotify.auth.is_connected():
                refresh_copies(session, spotify.client)
    except SpotifyError as exc:
        session.commit()  # a token that was refreshed or revoked on the way
        wait = exc.retry_after if isinstance(exc, SpotifyRateLimitError) else None
        _paused_until = time.monotonic() + max(PAUSE_SECONDS, wait or 0)
        return str(exc)
    return None


def song_names(session: SessionDep, settings: SettingsDep) -> None:
    """For every router that names songs. Comes after `require_login`."""
    if time.monotonic() >= _paused_until:
        read_names(session, settings)
