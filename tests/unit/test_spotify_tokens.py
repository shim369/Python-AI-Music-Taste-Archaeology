from __future__ import annotations

import stat
from datetime import UTC, datetime
from pathlib import Path

from music_taste.schemas.spotify import StoredToken
from music_taste.services.spotify.tokens import FileTokenStore

TOKEN = StoredToken(
    access_token="secret-access",
    refresh_token="secret-refresh",
    expires_at=datetime(2026, 10, 15, tzinfo=UTC),
    scope="user-library-read",
)


def test_round_trip_with_owner_only_permissions(tmp_path: Path) -> None:
    store = FileTokenStore(tmp_path / "secrets" / "spotify_token.json")

    store.save(TOKEN)

    assert store.load() == TOKEN
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert list(store.path.parent.iterdir()) == [store.path]  # no temp file left behind


def test_overwrite_keeps_permissions(tmp_path: Path) -> None:
    store = FileTokenStore(tmp_path / "t.json")
    store.save(TOKEN)

    store.save(TOKEN.model_copy(update={"access_token": "new"}))

    loaded = store.load()
    assert loaded is not None and loaded.access_token == "new"
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600


def test_missing_or_corrupt_file_means_logged_out(tmp_path: Path) -> None:
    store = FileTokenStore(tmp_path / "t.json")
    assert store.load() is None

    store.path.write_text("{not json")
    assert store.load() is None


def test_clear_is_idempotent(tmp_path: Path) -> None:
    store = FileTokenStore(tmp_path / "t.json")
    store.save(TOKEN)

    store.clear()
    store.clear()

    assert not store.path.exists()


def test_repr_hides_tokens() -> None:
    assert "secret" not in repr(TOKEN)
