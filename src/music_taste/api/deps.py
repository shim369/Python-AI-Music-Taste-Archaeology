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
from music_taste.security import LoginService

SESSION_COOKIE = "mt_session"


@lru_cache
def get_engine() -> Engine:
    # No migrations here: on Vercel they run once per deploy (`music-taste migrate`).
    return build_engine(get_settings().resolved_database_url)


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
