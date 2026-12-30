"""Names and covers of the user's Spotify songs, as copies that last a day.

Spotify's Developer Terms (IV.3.1) allow storing Spotify Content only for as long as it is
needed right now, and never as a database of it. So the library keeps the Spotify ID of a
song and what the user entered. Everything else about the song is read again from Spotify
when a page needs it, and shared by the pages of that day through `spotify_cache`.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from music_taste.database.base import utc_now
from music_taste.database.models import MetadataSource, SpotifyCache, Track
from music_taste.schemas.spotify import SpotifyTrack
from music_taste.services.spotify.client import TRACKS_PER_REQUEST, SpotifyClient

COPY_TTL = timedelta(days=1)
_PREFIX = "TRACK "


@dataclass(frozen=True)
class TrackCopy:
    title: str
    # Spotify ID and name, main artist first.
    artists: tuple[tuple[str, str], ...]
    album: str | None
    image_url: str | None


@dataclass(frozen=True)
class CopyCount:
    songs: int
    named: int


def read_copies(
    session: Session, spotify_ids: Collection[str] | None = None
) -> dict[str, TrackCopy | None]:
    """Copies that are still valid, by Spotify ID. None: Spotify no longer has the song."""
    stmt = select(SpotifyCache.key, SpotifyCache.response).where(
        SpotifyCache.key.startswith(_PREFIX), SpotifyCache.expires_at > utc_now()
    )
    if spotify_ids is not None:
        stmt = stmt.where(SpotifyCache.key.in_([_PREFIX + i for i in spotify_ids]))
    return {key.removeprefix(_PREFIX): _load(data) for key, data in session.execute(stmt)}


def keep_copies(session: Session, tracks: Mapping[str, SpotifyTrack | None]) -> None:
    """Stores copies for a day and deletes everything that has expired."""
    now = utc_now()
    session.execute(delete(SpotifyCache).where(SpotifyCache.expires_at <= now))
    keys = {_PREFIX + spotify_id: track for spotify_id, track in tracks.items()}
    if not keys:
        return
    try:
        with session.begin_nested():
            session.execute(delete(SpotifyCache).where(SpotifyCache.key.in_(list(keys))))
            session.add_all(
                SpotifyCache(key=key, response=_dump(t), fetched_at=now, expires_at=now + COPY_TTL)
                for key, t in keys.items()
            )
    except IntegrityError:
        # Another request stored the same songs a moment earlier: its copies are as good.
        session.expire_all()


def refresh_copies(session: Session, client: SpotifyClient) -> None:
    """Reads the songs without a valid copy from Spotify, committing after each request."""
    missing = missing_copies(session)
    for i in range(0, len(missing), TRACKS_PER_REQUEST):
        chunk = missing[i : i + TRACKS_PER_REQUEST]
        keep_copies(session, dict(zip(chunk, client.tracks(chunk), strict=True)))
        session.commit()


def missing_copies(session: Session) -> list[str]:
    stmt = (
        select(Track.spotify_id)
        .outerjoin(SpotifyCache, _valid_copy())
        .where(*_needs_copy(), SpotifyCache.key.is_(None))
        .order_by(Track.id)
    )
    return [i for i in session.scalars(stmt) if i is not None]


def count_copies(session: Session) -> CopyCount:
    songs, named = session.execute(
        select(func.count(Track.id), func.count(SpotifyCache.key))
        .outerjoin(SpotifyCache, _valid_copy())
        .where(*_needs_copy())
    ).one()
    return CopyCount(songs=songs, named=named)


def _needs_copy() -> tuple[ColumnElement[bool], ...]:
    # A song the user typed in keeps the user's own words, also when it is linked to Spotify.
    return Track.metadata_source == MetadataSource.SPOTIFY, Track.spotify_id.is_not(None)


def _valid_copy() -> ColumnElement[bool]:
    return and_(SpotifyCache.key == _PREFIX + Track.spotify_id, SpotifyCache.expires_at > utc_now())


def _dump(track: SpotifyTrack | None) -> dict[str, Any]:
    if track is None:
        return {"gone": True}
    return {
        "title": track.name,
        "artists": [[a.id, a.name] for a in track.artists if a.id is not None],
        "album": track.album.name if track.album else None,
        "image_url": track.album.best_image_url() if track.album else None,
    }


def _load(data: dict[str, Any]) -> TrackCopy | None:
    if data.get("gone"):
        return None
    return TrackCopy(
        title=data["title"],
        artists=tuple((spotify_id, name) for spotify_id, name in data["artists"]),
        album=data["album"],
        image_url=data["image_url"],
    )
