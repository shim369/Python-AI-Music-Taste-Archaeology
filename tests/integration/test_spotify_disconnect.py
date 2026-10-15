from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from music_taste.database.models import (
    Album,
    Artist,
    OAuthPending,
    RatingEvent,
    SpotifyCache,
    Tag,
    Track,
    TrackOriginKind,
    TrackRating,
    TrackTag,
    Verdict,
)
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.schemas.spotify import SpotifyTrack, StoredToken
from music_taste.services.library import LibraryService
from music_taste.services.spotify.disconnect import disconnect_spotify, preview_disconnect
from music_taste.services.spotify.importer import SpotifyImporter
from music_taste.services.spotify.tokens import MemoryTokenStore
from tests.spotify_data import track_json

NOW = datetime(2026, 10, 15, tzinfo=UTC)


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_disconnect_erases_spotify_data_and_token(session: Session) -> None:
    library = LibraryService(session)
    tag = library.create_tag(TagInput(name="哀愁"))
    manual = library.add_manual_track(ManualTrackInput(title="Song", artists=["Artist"])).track
    other_manual = library.add_manual_track(ManualTrackInput(title="Solo", artists=["Me"])).track
    importer = SpotifyImporter(session)
    importer.import_tracks(
        [SpotifyTrack.model_validate(track_json("trk1", "Song", artists=(("a1", "Artist"),)))],
        TrackOriginKind.SAVED,
    )
    imported = importer.import_tracks(
        [SpotifyTrack.model_validate(track_json("trk2", "Imported", artists=(("a2", "Band"),)))],
        TrackOriginKind.TOP_SHORT,
    ).track_ids[0]
    for track_id in (manual.id, imported):
        library.submit_queue_item(track_id, RatingInput(verdict=Verdict.LIKE, score=4), [tag.id])
    session.add(SpotifyCache(key="k", response={}, expires_at=NOW + timedelta(days=1)))
    session.add(OAuthPending(state="s", code_verifier="v", expires_at=NOW + timedelta(minutes=5)))
    session.flush()
    store = MemoryTokenStore(StoredToken(access_token="a", refresh_token="r", expires_at=NOW))

    preview = preview_disconnect(session)
    summary = disconnect_spotify(session, store)

    assert (preview.spotify_tracks, preview.linked_manual_tracks) == (1, 1)
    assert (summary.deleted_tracks, summary.unlinked_tracks) == (1, 1)
    assert store.token is None
    remaining = {t.id: t for t in library.list_tracks()}
    assert set(remaining) == {manual.id, other_manual.id}
    kept = remaining[manual.id]
    assert kept.spotify_url is None
    assert kept.origins == (TrackOriginKind.MANUAL,)
    assert kept.verdict is Verdict.LIKE and kept.tags == ("哀愁",)
    row = session.get(Track, manual.id)
    assert row is not None
    assert (row.spotify_id, row.isrc, row.duration_ms, row.spotify_fetched_at) == (None,) * 4
    # Ratings, history and tag links of the imported track are gone; the tag stays.
    assert count(session, TrackRating) == 1
    assert session.scalar(select(func.count()).where(RatingEvent.track_id == imported)) == 0
    assert count(session, TrackTag) == 1
    assert count(session, Tag) == 1
    assert {a.name for a in session.scalars(select(Artist))} == {"Artist", "Me"}
    assert count(session, Album) == 0
    assert count(session, SpotifyCache) == 0
    assert count(session, OAuthPending) == 0


def test_disconnect_on_manual_only_library_is_harmless(session: Session) -> None:
    library = LibraryService(session)
    library.add_manual_track(ManualTrackInput(title="Song", artists=["Artist"], album="LP"))

    summary = disconnect_spotify(session, MemoryTokenStore())

    assert (summary.deleted_tracks, summary.unlinked_tracks) == (0, 0)
    assert len(library.list_tracks()) == 1
    assert count(session, Album) == 1
