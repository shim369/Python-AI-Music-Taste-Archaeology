from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

import music_taste.database.models  # noqa: F401  (registers tables)
from music_taste.config import get_settings
from music_taste.database import Base, build_engine, build_session_factory


@pytest.fixture(autouse=True)
def isolated_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[None]:
    """Keep tests independent of the developer's `.env` and real data directory."""
    for name in (
        "MUSIC_TASTE_DATA_DIR",
        "MUSIC_TASTE_DATABASE_URL",
        "MUSIC_TASTE_SPOTIFY_CLIENT_ID",
        "MUSIC_TASTE_SPOTIFY_REDIRECT_URI",
        "MUSIC_TASTE_GEMINI_API_KEY",
        "MUSIC_TASTE_GEMINI_MODEL",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))  # no stray .env is picked up
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def engine() -> Iterator[Engine]:
    eng = build_engine("sqlite://")
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    factory = build_session_factory(engine)
    with factory() as s:
        yield s
