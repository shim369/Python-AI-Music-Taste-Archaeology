"""Queries for tracks, artists, albums and tags."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from music_taste.database.models import (
    Album,
    Artist,
    MetadataSource,
    RatingEvent,
    Tag,
    Track,
    TrackArtist,
    TrackTag,
)


def _track_with_relations() -> tuple[ORMOption, ...]:
    return (
        selectinload(Track.album),
        selectinload(Track.artist_links).selectinload(TrackArtist.artist),
        selectinload(Track.tag_links).selectinload(TrackTag.tag),
        selectinload(Track.origins),
        selectinload(Track.rating),
    )


class TrackRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, track_id: int) -> Track | None:
        return self._session.get(Track, track_id, options=_track_with_relations())

    def get_by_key(self, normalized_key: str) -> Track | None:
        return self._session.scalar(select(Track).where(Track.normalized_key == normalized_key))

    def get_by_spotify_id(self, spotify_id: str) -> Track | None:
        return self._session.scalar(select(Track).where(Track.spotify_id == spotify_id))

    def list_all(self) -> Sequence[Track]:
        stmt = select(Track).options(*_track_with_relations()).order_by(Track.created_at, Track.id)
        return self._session.scalars(stmt).all()

    def add(self, track: Track) -> Track:
        self._session.add(track)
        self._session.flush()
        return track

    def delete(self, track: Track) -> None:
        self._session.delete(track)
        self._session.flush()


class ArtistRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def find_manual(self, normalized_name: str) -> Artist | None:
        """An artist the user typed in. Rows that came from Spotify are not reused."""
        stmt = (
            select(Artist)
            .where(
                Artist.normalized_name == normalized_name,
                Artist.metadata_source == MetadataSource.MANUAL,
            )
            .order_by(Artist.id)
            .limit(1)
        )
        return self._session.scalar(stmt)

    def get_by_spotify_id(self, spotify_id: str) -> Artist | None:
        return self._session.scalar(select(Artist).where(Artist.spotify_id == spotify_id))


class AlbumRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_spotify_id(self, spotify_id: str) -> Album | None:
        return self._session.scalar(select(Album).where(Album.spotify_id == spotify_id))

    def find_for_artist(self, title: str, primary_artist_id: int) -> Album | None:
        """An album is only reused when the same primary artist already has a track on it.

        Matching on title alone would merge unrelated albums such as "Greatest Hits".
        """
        stmt = (
            select(Album)
            .join(Track, Track.album_id == Album.id)
            .join(TrackArtist, TrackArtist.track_id == Track.id)
            .where(
                Album.title == title,
                TrackArtist.artist_id == primary_artist_id,
                TrackArtist.position == 0,
            )
            .order_by(Album.id)
            .limit(1)
        )
        return self._session.scalar(stmt)


class TagRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, tag_id: int) -> Tag | None:
        return self._session.get(Tag, tag_id)

    def get_many(self, tag_ids: Sequence[int]) -> Sequence[Tag]:
        if not tag_ids:
            return []
        return self._session.scalars(select(Tag).where(Tag.id.in_(tag_ids))).all()

    def list_all(self) -> Sequence[Tag]:
        stmt = select(Tag).options(selectinload(Tag.track_links)).order_by(Tag.name)
        return self._session.scalars(stmt).all()

    def add(self, tag: Tag) -> Tag:
        self._session.add(tag)
        self._session.flush()
        return tag

    def delete(self, tag: Tag) -> None:
        self._session.delete(tag)
        self._session.flush()


class RatingEventRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_all(self) -> Sequence[RatingEvent]:
        stmt = select(RatingEvent).order_by(RatingEvent.occurred_at, RatingEvent.id)
        return self._session.scalars(stmt).all()
