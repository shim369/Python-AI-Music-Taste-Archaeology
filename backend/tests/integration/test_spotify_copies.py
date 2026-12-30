"""Developer Terms IV.3.1: Spotify's data about a song is a copy that lasts a day."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from datetime import timedelta
from typing import cast

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from music_taste.api import deps
from music_taste.api.deps import get_engine
from music_taste.config import get_settings
from music_taste.database.base import utc_now
from music_taste.database.models import (
    Album,
    Artist,
    MetadataSource,
    SpotifyCache,
    Track,
    TrackOriginKind,
)
from music_taste.schemas.library import ManualTrackInput
from music_taste.schemas.spotify import SpotifyTrack, StoredToken
from music_taste.services.gemini.errors import NamesUnreadError
from music_taste.services.gemini.names import require_names
from music_taste.services.library import DuplicateTrackError, LibraryService
from music_taste.services.library.service import GONE_TITLE, UNREAD_TITLE
from music_taste.services.spotify.client import API_BASE, SpotifyClient
from music_taste.services.spotify.copies import count_copies, missing_copies, refresh_copies
from music_taste.services.spotify.factory import token_store
from music_taste.services.spotify.importer import SpotifyImporter
from tests.spotify_data import track_json

Names = Callable[[str], SpotifyTrack | None]


def sp(track_id: str, name: str) -> SpotifyTrack:
    return SpotifyTrack.model_validate(track_json(track_id, name))


class FakeClient:
    def __init__(self, names: Names) -> None:
        self.asked: list[int] = []
        self._names = names

    def tracks(self, ids: Sequence[str]) -> list[SpotifyTrack | None]:
        self.asked.append(len(ids))
        return [self._names(i) for i in ids]


def refresh(session: Session, names: Names) -> FakeClient:
    client = FakeClient(names)
    refresh_copies(session, cast(SpotifyClient, client))
    return client


def fill(session: Session, *songs: tuple[str, str]) -> list[int]:
    imported = SpotifyImporter(session).import_tracks(
        [sp(i, name) for i, name in songs], TrackOriginKind.SAVED
    )
    return imported.track_ids


def a_day_later(session: Session) -> None:
    session.execute(update(SpotifyCache).values(expires_at=utc_now() - timedelta(seconds=1)))


def test_only_the_id_is_stored_for_good(session: Session) -> None:
    [track_id] = fill(session, ("trk1", "夜の曲"))

    row = session.get(Track, track_id)
    assert row is not None
    assert (row.spotify_id, row.title, row.normalized_key) == ("trk1", "", "spotify:trk1")
    assert (row.album_id, row.spotify_url, row.isrc, row.duration_ms) == (None,) * 4
    for table in (Artist, Album):
        assert session.scalar(select(func.count()).select_from(table)) == 0
    # Every table but the one with the copies.
    for table_name in Track.metadata.tables:
        if table_name != "spotify_cache":
            stored = session.execute(text(f"SELECT * FROM {table_name}")).all()  # noqa: S608
            assert "夜の曲" not in str(stored) and "Artist" not in str(stored)


def test_a_song_is_named_from_the_copy_until_it_expires(session: Session) -> None:
    [track_id] = fill(session, ("trk1", "夜の曲"))
    library = LibraryService(session)

    song = library.get_track(track_id)
    assert (song.title, song.artists, song.artist_ids) == ("夜の曲", ("Artist",), ("art1",))
    assert (song.album, song.image_url) == ("Album", "https://i.scdn.co/300")
    assert song.spotify_url == "https://open.spotify.com/track/trk1"
    assert library.list_tracks() == [song] and song.named

    a_day_later(session)
    song = library.get_track(track_id)
    assert (song.title, song.artists, song.image_url) == (UNREAD_TITLE, (), None)
    assert song.spotify_url is not None and not song.named
    with pytest.raises(NamesUnreadError):
        require_names([song])


def test_expired_copies_are_replaced_with_what_spotify_says_today(session: Session) -> None:
    ids = fill(session, *((f"t{i}", f"古い名前{i}") for i in range(120)))
    library = LibraryService(session)
    library.add_manual_track(ManualTrackInput(title="手入力", artists=["私"]))
    assert missing_copies(session) == []
    assert refresh(session, lambda i: None).asked == []

    a_day_later(session)
    session.add(SpotifyCache(key="GET /search?old", response={}, expires_at=utc_now()))
    client = refresh(session, lambda i: None if i == "t1" else sp(i, f"新しい名前{i}"))

    assert client.asked == [50, 50, 20]
    names = {t.id: t.title for t in library.list_tracks()}
    assert names[ids[0]] == "新しい名前t0" and names[ids[1]] == GONE_TITLE
    assert "手入力" in names.values()
    count = count_copies(session)
    assert (count.songs, count.named) == (120, 120)
    # Nothing old is left behind.
    keys = set(session.scalars(select(SpotifyCache.key)))
    assert len(keys) == 120 and "GET /search?old" not in keys


def test_the_same_song_is_recognized_by_todays_name(session: Session) -> None:
    [track_id] = fill(session, ("album-version", "Song"))
    again = SpotifyImporter(session).import_tracks([sp("single", "Song")], TrackOriginKind.SEARCH)
    assert (again.existing, again.track_ids) == (1, [track_id])

    with pytest.raises(DuplicateTrackError) as error:
        LibraryService(session).add_manual_track(ManualTrackInput(title="song", artists=["artist"]))
    assert error.value.existing_track_id == track_id


def test_names_from_before_are_used_only_while_spotify_cannot_be_asked(session: Session) -> None:
    session.add(
        Track(
            title="前の名前",
            normalized_key="前",
            spotify_id="old",
            metadata_source=MetadataSource.SPOTIFY,
        )
    )
    session.flush()
    library = LibraryService(session)
    assert [(t.title, t.named) for t in library.list_tracks()] == [("前の名前", True)]

    refresh(session, lambda i: sp(i, "今の名前"))
    assert [t.title for t in library.list_tracks()] == ["今の名前"]


# API ----------------------------------------------------------------------


@pytest.fixture
def router(monkeypatch: pytest.MonkeyPatch) -> Iterator[respx.MockRouter]:
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID", "test-client")
    monkeypatch.setattr(deps, "_paused_until", 0.0)
    get_settings.cache_clear()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as r:
        yield r


def connect_with(*spotify_ids: str) -> None:
    token = StoredToken(
        access_token="a", refresh_token="r", expires_at=utc_now() + timedelta(hours=1)
    )
    token_store(get_settings(), get_engine()).save(token)
    with Session(get_engine()) as s:
        fill(s, *((i, f"昨日の名前{i}") for i in spotify_ids))
        a_day_later(s)
        s.commit()


def test_pages_read_missing_names_once(router: respx.MockRouter, api: TestClient) -> None:
    connect_with("t1", "t2")
    # Spotify may answer with another release of the song; the place in the list counts.
    route = router.get(f"{API_BASE}/tracks").respond(
        json={"tracks": [track_json("other-release", "今日の名前"), None]}
    )

    assert [t["title"] for t in api.get("/api/tracks").json()] == ["今日の名前", GONE_TITLE]
    assert route.calls.last.request.url.params["ids"] == "t1,t2"
    assert api.get("/api/queue").json()["next"]["title"] == "今日の名前"
    status = api.get("/api/spotify/status").json()
    assert (status["songs"], status["songs_named"], status["names_error"]) == (2, 2, None)
    assert route.call_count == 1


def test_pages_still_open_when_spotify_fails(router: respx.MockRouter, api: TestClient) -> None:
    connect_with("t1")
    route = router.get(f"{API_BASE}/tracks").mock(
        return_value=httpx.Response(403, json={"error": {"message": "Forbidden"}})
    )

    assert [t["title"] for t in api.get("/api/tracks").json()] == [UNREAD_TITLE]
    assert api.get("/api/daily").status_code == 200
    assert route.call_count == 1  # Spotify is left alone for a minute...

    status = api.get("/api/spotify/status").json()  # ...unless the user looks into it.
    assert route.call_count == 2
    assert (status["songs"], status["songs_named"]) == (1, 0)
    assert "403" in status["names_error"]


def test_nothing_is_asked_without_a_login(router: respx.MockRouter, client: TestClient) -> None:
    connect_with("t1")
    route = router.get(f"{API_BASE}/tracks")
    assert client.get("/api/tracks").status_code == 401
    assert route.call_count == 0
