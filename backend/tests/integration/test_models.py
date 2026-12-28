from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from music_taste.database.models import (
    Album,
    Artist,
    MetadataSource,
    RatingEvent,
    Tag,
    Track,
    TrackArtist,
    TrackOrigin,
    TrackOriginKind,
    TrackRating,
    TrackTag,
    Verdict,
)


def make_track(session: Session, key: str = "song|artist", spotify_id: str | None = None) -> Track:
    track = Track(
        title="Song",
        normalized_key=key,
        spotify_id=spotify_id,
        metadata_source=MetadataSource.SPOTIFY if spotify_id else MetadataSource.MANUAL,
    )
    session.add(track)
    session.flush()
    return track


def test_track_with_artist_album_rating_and_tag(session: Session) -> None:
    album = Album(title="Album", metadata_source=MetadataSource.MANUAL)
    artist = Artist(name="Artist", normalized_name="artist", metadata_source=MetadataSource.MANUAL)
    tag = Tag(name="哀愁")
    track = make_track(session)
    track.album = album
    track.artist_links.append(TrackArtist(artist=artist, position=0))
    track.rating = TrackRating(verdict=Verdict.LIKE, score=4, comment="good")
    track.tag_links.append(TrackTag(tag=tag))
    track.origins.append(TrackOrigin(origin=TrackOriginKind.MANUAL))
    session.commit()
    session.expire_all()

    loaded = session.get(Track, track.id)
    assert loaded is not None
    assert loaded.album is not None and loaded.album.title == "Album"
    assert [link.artist.name for link in loaded.artist_links] == ["Artist"]
    assert loaded.rating is not None and loaded.rating.verdict is Verdict.LIKE
    assert [link.tag.name for link in loaded.tag_links] == ["哀愁"]


def test_pseudonym_is_internal_and_not_spotify_id(session: Session) -> None:
    track = make_track(session, spotify_id="4uLU6hMCjMI75M1A2tKUQC")

    assert track.pseudonym == f"T{track.id:04d}"
    assert "4uLU6hMCjMI75M1A2tKUQC" not in track.pseudonym


def test_duplicate_spotify_id_is_rejected(session: Session) -> None:
    make_track(session, key="a", spotify_id="same")
    with pytest.raises(IntegrityError):
        make_track(session, key="b", spotify_id="same")


def test_duplicate_normalized_key_is_rejected(session: Session) -> None:
    make_track(session, key="song|artist")
    with pytest.raises(IntegrityError):
        make_track(session, key="song|artist")


def test_manual_tracks_may_share_null_spotify_id(session: Session) -> None:
    make_track(session, key="a")
    make_track(session, key="b")

    assert session.scalar(select(func.count()).select_from(Track)) == 2


def test_only_one_current_rating_per_track(session: Session) -> None:
    track = make_track(session)
    session.add(TrackRating(track_id=track.id, verdict=Verdict.LIKE))
    session.flush()
    session.add(TrackRating(track_id=track.id, verdict=Verdict.DISLIKE))
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.parametrize("score", [0, 6])
def test_score_outside_one_to_five_is_rejected(session: Session, score: int) -> None:
    track = make_track(session)
    session.add(TrackRating(track_id=track.id, verdict=Verdict.LIKE, score=score))
    with pytest.raises(IntegrityError):
        session.flush()


def test_tag_names_are_unique(session: Session) -> None:
    session.add_all([Tag(name="浮遊感"), Tag(name="浮遊感")])
    with pytest.raises(IntegrityError):
        session.flush()


def test_invalid_enum_value_is_rejected_by_the_database(session: Session) -> None:
    track = make_track(session)
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO track_ratings (track_id, verdict, rated_at, updated_at) "
                "VALUES (:t, 'love', '2026-01-01', '2026-01-01')"
            ),
            {"t": track.id},
        )


def test_invalid_enum_value_is_rejected_by_the_orm(session: Session) -> None:
    track = make_track(session)
    session.add(TrackRating(track_id=track.id, verdict="love"))  # type: ignore[arg-type]
    with pytest.raises(StatementError):
        session.flush()


def test_deleting_track_removes_user_data_but_keeps_shared_entities(session: Session) -> None:
    artist = Artist(name="A", normalized_name="a", metadata_source=MetadataSource.MANUAL)
    tag = Tag(name="リズム")
    track = make_track(session)
    track.artist_links.append(TrackArtist(artist=artist))
    track.rating = TrackRating(verdict=Verdict.LIKE)
    track.rating_events.append(RatingEvent(verdict=Verdict.LIKE))
    track.tag_links.append(TrackTag(tag=tag))
    track.origins.append(TrackOrigin(origin=TrackOriginKind.SAVED))
    session.commit()

    session.delete(track)
    session.commit()

    for model in (TrackRating, RatingEvent, TrackTag, TrackOrigin, TrackArtist):
        assert session.scalar(select(func.count()).select_from(model)) == 0, model
    assert session.scalar(select(func.count()).select_from(Artist)) == 1
    assert session.scalar(select(func.count()).select_from(Tag)) == 1


def test_foreign_keys_are_enforced_at_database_level(session: Session) -> None:
    track = make_track(session)
    session.commit()

    session.execute(text("DELETE FROM tracks WHERE id = :id"), {"id": track.id})
    with pytest.raises(IntegrityError):
        session.execute(
            text(
                "INSERT INTO track_tags (track_id, tag_id, created_at) "
                "VALUES (999, 999, '2026-01-01')"
            )
        )


def test_datetimes_round_trip_as_utc(session: Session) -> None:
    jst = timezone(timedelta(hours=9))
    track = make_track(session)
    track.tags_reviewed_at = datetime(2026, 10, 14, 21, 0, tzinfo=jst)
    session.commit()
    session.expire_all()

    loaded = session.get(Track, track.id)
    assert loaded is not None
    assert loaded.tags_reviewed_at == datetime(2026, 10, 14, 12, 0, tzinfo=UTC)
    assert loaded.tags_reviewed_at.tzinfo is UTC
    assert loaded.created_at.tzinfo is UTC


def test_naive_datetimes_are_rejected(session: Session) -> None:
    track = make_track(session)
    track.tags_reviewed_at = datetime(2026, 10, 14, 12, 0)  # noqa: DTZ001
    with pytest.raises(StatementError, match="naive"):
        session.flush()
