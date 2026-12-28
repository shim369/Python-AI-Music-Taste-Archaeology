from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from music_taste.config import Settings
from music_taste.database import build_engine, build_session_factory, session_scope
from music_taste.database.migrate import upgrade_to_head
from music_taste.database.models import SpotifyToken, Tag
from music_taste.schemas.spotify import StoredToken
from music_taste.services.spotify.factory import token_store
from music_taste.services.spotify.tokens import (
    DbTokenStore,
    FileTokenStore,
    TokenCipher,
    import_legacy_token_file,
)

TOKEN = StoredToken(
    access_token="secret-access",
    refresh_token="secret-refresh",
    expires_at=datetime(2026, 12, 28, tzinfo=UTC),
    scope="user-library-read",
    display_name="Shim",
)
KEY = b"x" * 48


@pytest.fixture
def store(engine: Engine) -> DbTokenStore:
    return DbTokenStore(engine, TokenCipher(KEY))


def test_round_trip_is_encrypted_at_rest(engine: Engine, store: DbTokenStore) -> None:
    assert store.load() is None

    store.save(TOKEN)

    assert store.load() == TOKEN
    with Session(engine) as s:
        ciphertext = s.scalar(select(SpotifyToken.ciphertext))
    assert ciphertext is not None
    assert "secret" not in ciphertext and "Shim" not in ciphertext


def test_save_replaces_the_single_row(engine: Engine, store: DbTokenStore) -> None:
    store.save(TOKEN)
    store.save(TOKEN.model_copy(update={"access_token": "new"}))

    loaded = store.load()
    assert loaded is not None and loaded.access_token == "new"
    with Session(engine) as s:
        assert len(s.scalars(select(SpotifyToken)).all()) == 1


def test_another_key_cannot_read_the_token(engine: Engine, store: DbTokenStore) -> None:
    store.save(TOKEN)

    assert DbTokenStore(engine, TokenCipher(b"y" * 48)).load() is None


def test_clear_is_idempotent(store: DbTokenStore) -> None:
    store.save(TOKEN)

    store.clear()
    store.clear()

    assert store.load() is None


def test_token_survives_a_rolled_back_caller_on_server_databases(postgres_url: str) -> None:
    """Spotify may rotate the refresh token mid-import; a failed import must not lose it."""
    upgrade_to_head(postgres_url)
    eng = build_engine(postgres_url)
    try:
        with pytest.raises(RuntimeError), session_scope(build_session_factory(eng)) as session:
            session.add(Tag(name="途中で失敗"))
            session.flush()
            DbTokenStore(eng, TokenCipher(KEY), session=session).save(TOKEN)
            raise RuntimeError("import failed")

        assert DbTokenStore(eng, TokenCipher(KEY)).load() == TOKEN
        with Session(eng) as s:
            assert s.scalars(select(Tag)).all() == []
    finally:
        eng.dispose()


def test_sqlite_writes_through_the_callers_session(tmp_path: Path) -> None:
    """A second SQLite connection would block on the caller's own write lock."""
    url = f"sqlite:///{tmp_path / 'app.db'}"
    upgrade_to_head(url)
    eng = build_engine(url)
    try:
        with session_scope(build_session_factory(eng)) as session:
            session.add(Tag(name="先に書き込み"))
            session.flush()
            DbTokenStore(eng, TokenCipher(KEY), session=session).save(TOKEN)

        assert DbTokenStore(eng, TokenCipher(KEY)).load() == TOKEN
    finally:
        eng.dispose()


def test_legacy_token_file_is_moved_into_the_database(tmp_path: Path, store: DbTokenStore) -> None:
    path = tmp_path / "secrets" / "spotify_token.json"
    FileTokenStore(path).save(TOKEN)

    assert import_legacy_token_file(path, store) is True

    assert store.load() == TOKEN
    assert not path.exists()


def test_factory_moves_the_legacy_file_on_first_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    settings = Settings()
    FileTokenStore(settings.legacy_spotify_token_path).save(TOKEN)
    upgrade_to_head(settings.resolved_database_url)
    eng = build_engine(settings.resolved_database_url)
    try:
        assert token_store(settings, eng).load() == TOKEN
        assert not settings.legacy_spotify_token_path.exists()
    finally:
        eng.dispose()
