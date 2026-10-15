"""Disconnecting Spotify removes the token and every piece of Spotify-derived data (Policy I.1.2).

- Tracks imported from Spotify are deleted together with their ratings, history and
  tag links (the user is offered a CSV export first).
- Manually registered tracks stay, but lose the Spotify link fields and Spotify origins.
- Spotify-sourced artists and albums, the response cache and pending logins are deleted.
- Tags themselves are the user's own vocabulary and remain.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import ColumnElement, delete, func, select, update
from sqlalchemy.orm import Session

from music_taste.database.models import (
    Album,
    Artist,
    MetadataSource,
    OAuthPending,
    SpotifyCache,
    Track,
    TrackOrigin,
    TrackOriginKind,
)
from music_taste.services.spotify.tokens import TokenStore

SPOTIFY_ORIGINS = frozenset(k for k in TrackOriginKind if k is not TrackOriginKind.MANUAL)


@dataclass(frozen=True)
class DisconnectPreview:
    spotify_tracks: int
    linked_manual_tracks: int


@dataclass(frozen=True)
class DisconnectSummary:
    deleted_tracks: int
    unlinked_tracks: int


def preview_disconnect(session: Session) -> DisconnectPreview:
    return DisconnectPreview(
        spotify_tracks=_count(session, Track.metadata_source == MetadataSource.SPOTIFY),
        linked_manual_tracks=_count(
            session,
            Track.metadata_source == MetadataSource.MANUAL,
            Track.spotify_id.is_not(None),
        ),
    )


def disconnect_spotify(session: Session, store: TokenStore) -> DisconnectSummary:
    """Forget the token first, then erase the data; the caller commits the session."""
    store.clear()
    counts = preview_disconnect(session)

    # Ratings, rating history, tag links, artist links and origins go via ON DELETE CASCADE.
    session.execute(delete(Track).where(Track.metadata_source == MetadataSource.SPOTIFY))
    session.execute(
        update(Track)
        .where(Track.spotify_id.is_not(None))
        .values(
            spotify_id=None,
            spotify_url=None,
            isrc=None,
            duration_ms=None,
            spotify_fetched_at=None,
        )
    )
    session.execute(delete(TrackOrigin).where(TrackOrigin.origin.in_(SPOTIFY_ORIGINS)))
    session.execute(delete(Album).where(Album.metadata_source == MetadataSource.SPOTIFY))
    session.execute(delete(Artist).where(Artist.metadata_source == MetadataSource.SPOTIFY))
    session.execute(delete(SpotifyCache))
    session.execute(delete(OAuthPending))
    session.flush()
    session.expire_all()
    return DisconnectSummary(
        deleted_tracks=counts.spotify_tracks, unlinked_tracks=counts.linked_manual_tracks
    )


def _count(session: Session, *conditions: ColumnElement[bool]) -> int:
    return session.scalar(select(func.count()).select_from(Track).where(*conditions)) or 0
