"""Request-scoped resources for the web API."""

from __future__ import annotations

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

SESSION_COOKIE = "mt_session"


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
