from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from music_taste.database.models import (
    Album,
    Artist,
    MetadataSource,
    Track,
    TrackOriginKind,
    Verdict,
)
from music_taste.schemas.library import ManualTrackInput, RatingInput
from music_taste.schemas.spotify import SpotifyTrack
from music_taste.services.library import LibraryService
from music_taste.services.spotify.importer import (
    LIBRARY_SOURCES,
    SpotifyImporter,
    fetch_library_source,
)
from tests.spotify_data import track_json

FULL_WIDTH_SONG = "\uff53\uff4f\uff4e\uff47"  # "song" in full-width letters


def sp(*args: object, **kwargs: object) -> SpotifyTrack:
    return SpotifyTrack.model_validate(track_json(*args, **kwargs))  # type: ignore[arg-type]


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_new_track_is_created_as_unrated_candidate(session: Session) -> None:
    summary = SpotifyImporter(session).import_tracks(
        [sp(artists=(("a1", "Main"), ("a2", "Guest")))], TrackOriginKind.SAVED
    )

    assert (summary.created, summary.linked, summary.existing, summary.skipped) == (1, 0, 0, 0)
    t = LibraryService(session).get_track(summary.track_ids[0])
    assert t.title == "Song"
    assert t.artists == ("Main", "Guest")
    assert t.album == "Album"
    assert t.image_url == "https://i.scdn.co/300"
    assert t.spotify_url == "https://open.spotify.com/track/trk1"
    assert t.metadata_source is MetadataSource.SPOTIFY
    assert t.origins == (TrackOriginKind.SAVED,)
    assert t.verdict is Verdict.UNRATED
    row = session.get(Track, t.id)
    assert row is not None and (row.isrc, row.duration_ms) == ("ISRCtrk1", 201000)


def test_importing_twice_does_not_duplicate(session: Session) -> None:
    importer = SpotifyImporter(session)
    importer.import_tracks([sp()], TrackOriginKind.SAVED)

    again = importer.import_tracks([sp(), sp()], TrackOriginKind.SAVED)
    other = importer.import_tracks([sp()], TrackOriginKind.TOP_SHORT)

    assert (again.created, again.existing) == (0, 1)
    assert other.existing == 1
    assert (count(session, Track), count(session, Artist), count(session, Album)) == (1, 1, 1)
    t = LibraryService(session).list_tracks()[0]
    assert set(t.origins) == {TrackOriginKind.SAVED, TrackOriginKind.TOP_SHORT}


def test_artists_and_albums_are_shared_by_spotify_id(session: Session) -> None:
    SpotifyImporter(session).import_tracks(
        [sp("t1", "One"), sp("t2", "Two"), sp("t3", "Three", album=("alb2", "Other"))],
        TrackOriginKind.SAVED,
    )

    assert (count(session, Track), count(session, Artist), count(session, Album)) == (3, 1, 2)


def test_manual_track_gains_spotify_link_but_keeps_its_data(session: Session) -> None:
    library = LibraryService(session)
    manual = library.add_manual_track(
        ManualTrackInput(title=FULL_WIDTH_SONG, artists=["ARTIST"], album="My Album")
    ).track
    library.rate_track(manual.id, RatingInput(verdict=Verdict.LIKE, score=5))

    summary = SpotifyImporter(session).import_tracks([sp()], TrackOriginKind.RECENT)

    assert (summary.created, summary.linked) == (0, 1)
    t = library.get_track(manual.id)
    assert (t.title, t.artists, t.album) == (FULL_WIDTH_SONG, ("ARTIST",), "My Album")
    assert t.metadata_source is MetadataSource.MANUAL
    assert t.spotify_url == "https://open.spotify.com/track/trk1"
    assert t.verdict is Verdict.LIKE
    assert set(t.origins) == {TrackOriginKind.MANUAL, TrackOriginKind.RECENT}
    assert count(session, Track) == 1


def test_same_song_with_another_spotify_id_is_not_duplicated(session: Session) -> None:
    importer = SpotifyImporter(session)
    first = importer.import_tracks([sp("album-version")], TrackOriginKind.SAVED)

    second = importer.import_tracks(
        [sp("single-version", album=("alb9", "Single"))], TrackOriginKind.TOP_LONG
    )

    assert second.existing == 1
    assert second.track_ids == first.track_ids
    row = session.get(Track, first.track_ids[0])
    assert row is not None and row.spotify_id == "album-version"


def test_local_files_and_incomplete_entries_are_skipped(session: Session) -> None:
    summary = SpotifyImporter(session).import_tracks(
        [sp(is_local=True), sp("t2", artists=((None, "Unknown"),)), sp("t3", artists=())],
        TrackOriginKind.SAVED,
    )

    assert summary.skipped == 3
    assert count(session, Track) == 0


def test_track_without_album(session: Session) -> None:
    summary = SpotifyImporter(session).import_tracks([sp(album=None)], TrackOriginKind.SEARCH)

    assert LibraryService(session).get_track(summary.track_ids[0]).album is None


def test_manual_origin_is_rejected(session: Session) -> None:
    with pytest.raises(ValueError, match="manual"):
        SpotifyImporter(session).import_tracks([sp()], TrackOriginKind.MANUAL)


def test_known_spotify_ids(session: Session) -> None:
    importer = SpotifyImporter(session)
    importer.import_tracks([sp("t1", "One")], TrackOriginKind.SEARCH)

    assert importer.known_spotify_ids(["t1", "t2"]) == {"t1"}
    assert importer.known_spotify_ids([]) == set()


class StubClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, object]] = []

    def saved_tracks(self, *, max_items: int) -> list[SpotifyTrack]:
        self.calls.append(("saved", max_items))
        return [sp("s")]

    def recently_played(self) -> list[SpotifyTrack]:
        self.calls.append(("recent", None))
        return [sp("r")]

    def top_tracks(self, time_range: str) -> list[SpotifyTrack]:
        self.calls.append(("top", time_range))
        return [sp("t")]


def test_fetch_library_source_dispatches_by_origin() -> None:
    client = StubClient()

    for origin in LIBRARY_SOURCES:
        fetch_library_source(client, origin, saved_max=300)  # type: ignore[arg-type]

    assert client.calls == [
        ("saved", 300),
        ("top", "short_term"),
        ("top", "medium_term"),
        ("top", "long_term"),
        ("recent", None),
    ]
    with pytest.raises(ValueError, match="library source"):
        fetch_library_source(client, TrackOriginKind.SEARCH, saved_max=1)  # type: ignore[arg-type]


def test_a_large_batch_uses_a_fixed_number_of_queries(session: Session) -> None:
    # The hosted database is a network round trip away; per-track lookups timed out.
    from sqlalchemy import event

    tracks = [
        sp(
            f"t{i}",
            f"Song {i}",
            artists=((f"a{i % 30}", f"Artist {i % 30}"),),
            album=(f"al{i % 40}", f"Album {i % 40}"),
        )
        for i in range(300)
    ]
    statements: list[str] = []
    engine = session.get_bind()

    def count(*args: object) -> None:
        statements.append(str(args[2]))

    event.listen(engine, "before_cursor_execute", count)
    try:
        first = SpotifyImporter(session).import_tracks(tracks, TrackOriginKind.SAVED)
        created_queries = len(statements)
        statements.clear()
        again = SpotifyImporter(session).import_tracks(tracks, TrackOriginKind.TOP_SHORT)
    finally:
        event.remove(engine, "before_cursor_execute", count)

    selects = [q for q in statements if q.lstrip().upper().startswith("SELECT")]
    assert first.created == 300
    assert again.existing == 300
    assert len(selects) < 10
    assert len(statements) < 15
    if engine.dialect.name == "postgresql":  # SQLite runs in-process and inserts row by row
        assert created_queries < 30
    assert len(set(again.track_ids)) == 300


def test_same_song_twice_in_one_batch_becomes_one_track(session: Session) -> None:
    summary = SpotifyImporter(session).import_tracks(
        [sp("single", "Song"), sp("album", "Song")], TrackOriginKind.SAVED
    )

    assert (summary.created, summary.existing) == (1, 1)
    assert summary.track_ids[0] == summary.track_ids[1]
    assert count(session, Track) == 1
