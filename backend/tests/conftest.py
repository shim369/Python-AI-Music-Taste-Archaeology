from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

import music_taste.database.models  # noqa: F401  (registers tables)
from music_taste.config import get_settings
from music_taste.config.settings import normalize_database_url
from music_taste.database import Base, build_engine, build_session_factory

# Set to a throwaway Postgres database (its tables are dropped) to run the suite against
# Postgres, e.g. postgresql://postgres@127.0.0.1:5432/music_test (see docker-compose.yml).
POSTGRES_TEST_URL_ENV = "MUSIC_TASTE_TEST_POSTGRES_URL"


@pytest.fixture(autouse=True)
def isolated_settings(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[None]:
    """Keep tests independent of the developer's `.env` and real data directory."""
    for name in (
        "MUSIC_TASTE_DATA_DIR",
        "MUSIC_TASTE_DATABASE_URL",
        "DATABASE_URL",
        "POSTGRES_URL",
        "MUSIC_TASTE_AUTO_MIGRATE",
        "MUSIC_TASTE_SECRET_KEY",
        "MUSIC_TASTE_LOGIN_USERNAME",
        "MUSIC_TASTE_LOGIN_PASSWORD_HASH",
        "MUSIC_TASTE_SESSION_TTL_HOURS",
        "MUSIC_TASTE_COOKIE_SECURE",
        "MUSIC_TASTE_SPOTIFY_CLIENT_ID",
        "MUSIC_TASTE_SPOTIFY_REDIRECT_URI",
        "MUSIC_TASTE_GEMINI_API_KEY",
        "MUSIC_TASTE_GEMINI_MODEL",
        "VERCEL",
        "VERCEL_ENV",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))  # no stray .env is picked up
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def postgres_test_url() -> str | None:
    url = os.environ.get(POSTGRES_TEST_URL_ENV)
    return normalize_database_url(url) if url else None


def reset_postgres(url: str) -> None:
    eng = build_engine(url)
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    eng.dispose()


@pytest.fixture
def postgres_url() -> str:
    """An empty Postgres database; the test is skipped when none is configured."""
    url = postgres_test_url()
    if url is None:
        pytest.skip(f"set {POSTGRES_TEST_URL_ENV} to run Postgres tests")
    reset_postgres(url)
    return url


@pytest.fixture
def engine() -> Iterator[Engine]:
    url = postgres_test_url()
    if url is not None:
        reset_postgres(url)
        eng = build_engine(url)
    else:
        eng = build_engine("sqlite://")
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    factory = build_session_factory(engine)
    with factory() as s:
        yield s
