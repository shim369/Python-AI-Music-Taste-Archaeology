"""Process-wide resources shared across Streamlit reruns."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import streamlit as st
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from music_taste.config import get_settings
from music_taste.database import build_engine, build_session_factory, session_scope
from music_taste.database.migrate import upgrade_to_head


@st.cache_resource
def get_engine() -> Engine:
    settings = get_settings()
    url = settings.resolved_database_url
    if settings.should_auto_migrate:
        # Local SQLite only by default; a hosted database is migrated at deploy time.
        upgrade_to_head(url)
    return build_engine(url)


def get_session_factory() -> sessionmaker[Session]:
    return build_session_factory(get_engine())


def reset_engine() -> None:
    """Close pooled connections and forget the cached engine (tests, settings changes)."""
    get_engine().dispose()
    get_engine.clear()


@contextmanager
def open_session() -> Iterator[Session]:
    """One unit of work per user action; services return detached read models."""
    with session_scope(get_session_factory()) as session:
        yield session
