"""Turn Spotify tracks into library entries awaiting the user's rating (design §2.5).

Only the Spotify ID is stored for good. Titles, artists and covers are copies that last a
day (`copies.py`). Ranks, play times and counts are not kept at all: the origin table records
*where* a track came from, nothing more.

Matching order:
1. Same Spotify ID → already imported; only the origin is added.
2. Same normalized title + primary artist → the existing track is kept as is. A manual
   track gains the Spotify link fields (its title, artists and album stay untouched);
   a track already linked to another Spotify ID (e.g. the single vs. the album version)
   only gains the origin.
3. Otherwise a new Spotify-sourced track is created.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from music_taste.database.base import utc_now
from music_taste.database.models import (
    MetadataSource,
    Track,
    TrackOrigin,
    TrackOriginKind,
)
from music_taste.schemas.spotify import SpotifyArtistRef, SpotifyTrack
from music_taste.services.spotify.client import SpotifyClient, TimeRange
from music_taste.services.spotify.copies import keep_copies, read_copies
from music_taste.utils.normalize import track_key

LIBRARY_SOURCES = (
    TrackOriginKind.SAVED,
    TrackOriginKind.TOP_SHORT,
    TrackOriginKind.TOP_MEDIUM,
    TrackOriginKind.TOP_LONG,
    TrackOriginKind.RECENT,
)
_TIME_RANGES: dict[TrackOriginKind, TimeRange] = {
    TrackOriginKind.TOP_SHORT: "short_term",
    TrackOriginKind.TOP_MEDIUM: "medium_term",
    TrackOriginKind.TOP_LONG: "long_term",
}


def fetch_library_source(
    client: SpotifyClient, origin: TrackOriginKind, *, saved_max: int
) -> list[SpotifyTrack]:
    """Tracks for one of the user's library sources. Order is not kept: ranks are not stored."""
    if origin is TrackOriginKind.SAVED:
        return client.saved_tracks(max_items=saved_max)
    if origin is TrackOriginKind.RECENT:
        return client.recently_played()
    if origin in _TIME_RANGES:
        return client.top_tracks(_TIME_RANGES[origin])
    raise ValueError(f"not a library source: {origin}")


@dataclass
class ImportSummary:
    created: int = 0
    linked: int = 0  # a manually registered track gained its Spotify link
    existing: int = 0  # already in the library
    skipped: int = 0  # local files or entries without an ID or artist
    track_ids: list[int] = field(default_factory=list)

    @property
    def processed(self) -> int:
        return self.created + self.linked + self.existing + self.skipped


# Keep each IN (...) list well below SQLite's and Postgres' parameter limits.
_CHUNK = 500


def _chunks(values: Sequence[str]) -> Iterator[Sequence[str]]:
    for i in range(0, len(values), _CHUNK):
        yield values[i : i + _CHUNK]


class SpotifyImporter:
    """Imports a batch with a fixed number of queries.

    The hosted database can be far from the function (every query is a network round
    trip), so existing tracks are loaded up front with a few
    `IN (...)` queries and new rows are written in one flush at the end, instead of
    looking each track up on its own.
    """

    def __init__(self, session: Session, now: Callable[[], datetime] = utc_now) -> None:
        self._session = session
        self._now = now

    def known_spotify_ids(self, spotify_ids: Collection[str]) -> set[str]:
        """Which of these Spotify tracks are already in the library (by ID)."""
        if not spotify_ids:
            return set()
        stmt = select(Track.spotify_id).where(Track.spotify_id.in_(spotify_ids))
        return {sid for sid in self._session.scalars(stmt) if sid is not None}

    def import_tracks(
        self, tracks: Iterable[SpotifyTrack], origin: TrackOriginKind
    ) -> ImportSummary:
        if origin is TrackOriginKind.MANUAL:
            raise ValueError("Spotify imports cannot use the manual origin")
        summary = ImportSummary()
        items: list[tuple[SpotifyTrack, list[SpotifyArtistRef]]] = []
        seen: set[str] = set()
        for item in tracks:
            if item.id is not None and item.id in seen:
                continue
            if item.id is not None:
                seen.add(item.id)
            artist_refs = [a for a in item.artists if a.id is not None]
            if item.is_local or item.id is None or not artist_refs:
                summary.skipped += 1
                continue
            items.append((item, artist_refs))
        if not items:
            return summary

        cache = _Prefetched.load(self._session, items)
        imported: list[Track] = []
        # Lookups come from the prefetched maps, so nothing needs flushing mid-loop.
        with self._session.no_autoflush:
            for item, artist_refs in items:
                imported.append(self._import_one(item, artist_refs, origin, summary, cache))
        self._session.flush()
        keep_copies(self._session, {item.id: item for item, _ in items if item.id is not None})
        summary.track_ids = [t.id for t in imported]
        return summary

    def _import_one(
        self,
        item: SpotifyTrack,
        artist_refs: list[SpotifyArtistRef],
        origin: TrackOriginKind,
        summary: ImportSummary,
        cache: _Prefetched,
    ) -> Track:
        if item.id is None:  # filtered out in import_tracks
            raise ValueError("a Spotify track without an ID cannot be imported")
        key = track_key(item.name, artist_refs[0].name)
        track = cache.tracks_by_spotify_id.get(item.id)
        if track is not None:
            summary.existing += 1
        else:
            track = cache.tracks_by_key.get(key)
            if track is None:
                track = self._create(item.id, key, cache)
                summary.created += 1
            elif track.spotify_id is None:
                track.spotify_id = item.id
                track.spotify_fetched_at = self._now()
                summary.linked += 1
            else:
                summary.existing += 1
            if track.spotify_id == item.id:
                cache.tracks_by_spotify_id[item.id] = track

        self._add_origin(track, origin)
        return track

    def _create(self, spotify_id: str, key: str, cache: _Prefetched) -> Track:
        track = Track(
            title="",
            # The column is unique, and the real title must not be stored.
            normalized_key=f"spotify:{spotify_id}",
            metadata_source=MetadataSource.SPOTIFY,
            spotify_id=spotify_id,
            spotify_fetched_at=self._now(),
            origins=[],
        )
        self._session.add(track)
        cache.tracks_by_key[key] = track
        return track

    def _add_origin(self, track: Track, origin: TrackOriginKind) -> None:
        if all(o.origin is not origin for o in track.origins):
            track.origins.append(TrackOrigin(origin=origin, first_seen_at=self._now()))


@dataclass
class _Prefetched:
    """Existing rows a batch can match, loaded with a few queries."""

    tracks_by_spotify_id: dict[str, Track]
    # By title and main artist: the user's own words, or today's copies of Spotify's.
    tracks_by_key: dict[str, Track]

    @classmethod
    def load(
        cls, session: Session, items: list[tuple[SpotifyTrack, list[SpotifyArtistRef]]]
    ) -> _Prefetched:
        keys = {track_key(i.name, refs[0].name) for i, refs in items}
        same_song = {
            spotify_id: key
            for spotify_id, copy in read_copies(session).items()
            if copy is not None
            and copy.artists
            and (key := track_key(copy.title, copy.artists[0][1])) in keys
        }
        wanted = sorted({i.id for i, _ in items if i.id is not None} | same_song.keys())

        tracks: dict[int, Track] = {}
        for column, values in ((Track.spotify_id, wanted), (Track.normalized_key, sorted(keys))):
            for chunk in _chunks(values):
                stmt = select(Track).where(column.in_(chunk)).options(selectinload(Track.origins))
                tracks.update({t.id: t for t in session.scalars(stmt)})
        by_id = {t.spotify_id: t for t in tracks.values() if t.spotify_id}
        by_key = {t.normalized_key: t for t in tracks.values()}
        by_key |= {key: by_id[i] for i, key in same_song.items() if i in by_id}
        return cls(tracks_by_spotify_id=by_id, tracks_by_key=by_key)
