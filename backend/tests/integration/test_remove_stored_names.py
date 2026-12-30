"""The migration that removes Spotify's song information stored by older versions."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Engine, text

from music_taste.database import build_engine
from music_taste.database.migrate import alembic_config, upgrade_to_head
from tests.conftest import postgres_test_url, reset_postgres

BEFORE = "c4d80f3b15ae"
NOW = "2026-12-01 00:00:00"

# Everything that came from Spotify contains this word, except the Spotify IDs of the songs.
SECRET = "SPOTIFYDATA"


def insert(engine: Engine, table: str, *rows: dict[str, Any]) -> None:
    with engine.begin() as conn:
        for row in rows:
            columns = ", ".join(row)
            values = ", ".join(f":{c}" for c in row)
            conn.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({values})"), row)  # noqa: S608


def rows(engine: Engine, query: str) -> list[tuple[Any, ...]]:
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text(query))]


@pytest.fixture
def old(tmp_path: Path) -> Iterator[Engine]:
    """A library as the version before the daily copies left it."""
    url = postgres_test_url()
    if url is not None:
        reset_postgres(url)
    else:
        url = f"sqlite:///{tmp_path / 'app.db'}"
    command.upgrade(alembic_config(url), BEFORE)
    engine = build_engine(url)

    def named(id: int, source: str, spotify_id: str | None, **more: Any) -> dict[str, Any]:
        return {
            "id": id,
            "metadata_source": source,
            "spotify_id": spotify_id,
            "spotify_fetched_at": NOW if spotify_id else None,
            "created_at": NOW,
            **more,
        }

    def artist(id: int, name: str, spotify_id: str | None) -> dict[str, Any]:
        source = "spotify" if spotify_id else "manual"
        return named(id, source, spotify_id, name=name, normalized_name=name.lower())

    def album(id: int, title: str, spotify_id: str | None) -> dict[str, Any]:
        image = f"https://i.scdn.co/{SECRET}" if spotify_id else None
        released = "2020-01-01" if spotify_id else None
        source = "spotify" if spotify_id else "manual"
        return named(id, source, spotify_id, title=title, image_url=image, release_date=released)

    def track(
        id: int, title: str, source: str, spotify_id: str | None, album: int | None
    ) -> dict[str, Any]:
        linked = spotify_id is not None
        return named(
            id,
            source,
            spotify_id,
            title=title,
            normalized_key=f"{title.lower()}|x",
            album_id=album,
            spotify_url=f"https://open.spotify.com/{SECRET}" if linked else None,
            isrc=SECRET if linked else None,
            duration_ms=1000 if linked else None,
        )

    insert(
        engine,
        "artists",
        artist(1, f"{SECRET} only imported", f"{SECRET}a1"),
        artist(2, "Shared", f"{SECRET}a2"),
        artist(3, "Mine", None),
    )
    insert(
        engine,
        "albums",
        album(1, f"{SECRET} only imported", f"{SECRET}b1"),
        album(2, "Shared album", f"{SECRET}b2"),
        album(3, "My album", None),
    )
    insert(
        engine,
        "tracks",
        track(1, f"{SECRET} one", "spotify", "id1", 1),
        track(2, f"{SECRET} two", "spotify", "id2", 2),
        track(3, "Typed in", "manual", None, 2),
        track(4, "Typed in and linked", "manual", "id4", 3),
    )
    links = [(1, 1), (2, 2), (2, 1), (3, 2), (4, 3)]
    insert(
        engine,
        "track_artists",
        *({"track_id": t, "artist_id": a, "position": int((t, a) == (2, 1))} for t, a in links),
    )
    insert(
        engine,
        "track_ratings",
        {
            "track_id": 1,
            "verdict": "like",
            "score": 5,
            "comment": "夜に聴く",
            "rated_at": NOW,
            "updated_at": NOW,
        },
    )
    insert(
        engine,
        "rating_events",
        {"track_id": 1, "verdict": "like", "score": 5, "occurred_at": NOW},
    )
    insert(engine, "tags", {"id": 1, "name": "哀愁", "created_at": NOW})
    insert(engine, "track_tags", {"track_id": 1, "tag_id": 1, "created_at": NOW})
    insert(engine, "track_origins", {"track_id": 1, "origin": "saved", "first_seen_at": NOW})
    insert(
        engine,
        "daily_tracks",
        {"day": "2026-12-01", "position": 0, "track_id": 1, "label": "#哀愁"},
    )
    yield engine
    engine.dispose()


def upgrade(engine: Engine) -> None:
    upgrade_to_head(engine.url.render_as_string(hide_password=False))


KEPT = (
    "SELECT track_id, verdict, score, comment FROM track_ratings",
    "SELECT track_id, verdict, score FROM rating_events",
    "SELECT * FROM tags",
    "SELECT * FROM track_tags",
    "SELECT * FROM track_origins",
    "SELECT * FROM daily_tracks",
)


def test_nothing_from_spotify_is_left_but_the_song_ids(old: Engine) -> None:
    tables = ("tracks", "artists", "albums")
    assert all(SECRET in str(rows(old, f"SELECT * FROM {t}")) for t in tables)  # noqa: S608

    upgrade(old)

    for table in tables:
        assert SECRET not in str(rows(old, f"SELECT * FROM {table}"))  # noqa: S608
    assert rows(
        old,
        "SELECT id, title, normalized_key, spotify_id, album_id, spotify_url, isrc, duration_ms "
        "FROM tracks WHERE metadata_source = 'spotify' ORDER BY id",
    ) == [
        (1, "", "spotify:id1", "id1", None, None, None, None),
        (2, "", "spotify:id2", "id2", None, None, None, None),
    ]


def test_what_the_user_entered_is_kept(old: Engine) -> None:
    before = [rows(old, q) for q in KEPT]

    upgrade(old)

    assert [rows(old, q) for q in KEPT] == before and all(before)
    assert rows(
        old,
        "SELECT id, title, normalized_key, spotify_id, album_id, isrc FROM tracks "
        "WHERE metadata_source = 'manual' ORDER BY id",
    ) == [
        (3, "Typed in", "typed in|x", None, 2, None),
        (4, "Typed in and linked", "typed in and linked|x", "id4", 3, None),
    ]
    assert rows(old, "SELECT track_id, artist_id FROM track_artists ORDER BY track_id") == [
        (3, 2),
        (4, 3),
    ]
    # Rows shared with imported songs are now the user's own.
    assert rows(old, "SELECT id, name, metadata_source, spotify_id FROM artists ORDER BY id") == [
        (2, "Shared", "manual", None),
        (3, "Mine", "manual", None),
    ]
    assert rows(
        old, "SELECT id, title, metadata_source, image_url, release_date FROM albums ORDER BY id"
    ) == [
        (2, "Shared album", "manual", None, None),
        (3, "My album", "manual", None, None),
    ]


def test_running_it_again_changes_nothing(old: Engine) -> None:
    upgrade(old)
    before = rows(old, "SELECT * FROM tracks ORDER BY id")
    url = old.url.render_as_string(hide_password=False)
    command.downgrade(alembic_config(url), BEFORE)
    upgrade(old)
    assert rows(old, "SELECT * FROM tracks ORDER BY id") == before
