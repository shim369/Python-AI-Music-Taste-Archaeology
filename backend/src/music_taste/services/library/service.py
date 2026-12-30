"""Use cases for the music library: tracks, ratings, tags and the rating queue."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from music_taste.database.base import utc_now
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
from music_taste.repositories.library import (
    AlbumRepository,
    ArtistRepository,
    TagRepository,
    TrackRepository,
)
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.spotify.copies import TrackCopy, read_copies
from music_taste.utils.normalize import loose_track_key, normalize_text, track_key

SPOTIFY_TRACK_URL = "https://open.spotify.com/track/"
# Stand in for a title: Spotify could not be asked today, or no longer has the song.
UNREAD_TITLE = "（曲名を読めません）"
GONE_TITLE = "（Spotify にない曲）"

# --- Errors ---------------------------------------------------------------


class LibraryError(Exception):
    """Base class for errors the UI shows to the user."""


class NotFoundError(LibraryError):
    pass


class DuplicateTrackError(LibraryError):
    def __init__(self, existing_track_id: int) -> None:
        super().__init__("この曲はすでに登録されています")
        self.existing_track_id = existing_track_id


class TagConflictError(LibraryError):
    pass


# --- Read models ----------------------------------------------------------


@dataclass(frozen=True)
class TrackSummary:
    id: int
    pseudonym: str
    title: str
    artists: tuple[str, ...]
    # Same artist, same ID. Spotify's for songs from Spotify, "manual:1" for the user's own.
    artist_ids: tuple[str, ...]
    album: str | None
    image_url: str | None
    spotify_url: str | None
    metadata_source: MetadataSource
    origins: tuple[TrackOriginKind, ...]
    verdict: Verdict
    score: int | None
    comment: str | None
    rated_at: datetime | None
    tags: tuple[str, ...]
    tag_ids: tuple[int, ...]
    tags_reviewed: bool
    created_at: datetime
    # False while the title and artists of a Spotify song could not be read.
    named: bool = True

    @property
    def primary_artist(self) -> str:
        return self.artists[0] if self.artists else ""

    @property
    def is_rated(self) -> bool:
        return self.verdict is not Verdict.UNRATED


@dataclass(frozen=True)
class TagSummary:
    id: int
    name: str
    description: str | None
    track_count: int


@dataclass(frozen=True)
class TrackFilter:
    text: str = ""
    verdicts: frozenset[Verdict] = field(default_factory=frozenset)
    tag_ids: frozenset[int] = field(default_factory=frozenset)
    origin: TrackOriginKind | None = None
    tags_unreviewed_only: bool = False

    def matches(self, track: TrackSummary) -> bool:
        if self.text:
            needle = normalize_text(self.text)
            haystack = normalize_text(" ".join((track.title, *track.artists, track.album or "")))
            if needle not in haystack:
                return False
        if self.verdicts and track.verdict not in self.verdicts:
            return False
        if self.tag_ids and not self.tag_ids.issubset(track.tag_ids):
            return False
        if self.origin is not None and self.origin not in track.origins:
            return False
        return not (self.tags_unreviewed_only and track.tags_reviewed)


@dataclass(frozen=True)
class AddTrackResult:
    track: TrackSummary
    possible_duplicates: tuple[TrackSummary, ...]


@dataclass(frozen=True)
class _Description:
    """What a song is called. The user's words for manual tracks, Spotify's for the others."""

    title: str
    artists: tuple[str, ...] = ()
    artist_ids: tuple[str, ...] = ()
    album: str | None = None
    image_url: str | None = None
    named: bool = True


def _describe(track: Track, copies: Mapping[str, TrackCopy | None]) -> _Description:
    spotify_id = track.spotify_id
    from_spotify = track.metadata_source is MetadataSource.SPOTIFY
    if from_spotify and spotify_id is not None and spotify_id in copies:
        copy = copies[spotify_id]
        if copy is None:
            return _Description(GONE_TITLE)
        return _Description(
            title=copy.title,
            artists=tuple(name for _, name in copy.artists),
            artist_ids=tuple(artist_id for artist_id, _ in copy.artists),
            album=copy.album,
            image_url=copy.image_url,
        )
    # Manual tracks. Also Spotify songs from before Dec 31, 2026, whose names are still in the
    # database, on a day when Spotify cannot be asked. New ones have no name there.
    if not track.title:
        return _Description(UNREAD_TITLE, named=False)
    return _Description(
        title=track.title,
        artists=tuple(link.artist.name for link in track.artist_links),
        artist_ids=tuple(
            link.artist.spotify_id or f"manual:{link.artist_id}" for link in track.artist_links
        ),
        album=track.album.title if track.album else None,
        image_url=track.album.image_url if track.album else None,
    )


def summarize(track: Track, copies: Mapping[str, TrackCopy | None]) -> TrackSummary:
    about = _describe(track, copies)
    rating = track.rating
    links = sorted(track.tag_links, key=lambda link: link.tag.name)
    return TrackSummary(
        id=track.id,
        pseudonym=track.pseudonym,
        title=about.title,
        artists=about.artists,
        artist_ids=about.artist_ids,
        album=about.album,
        image_url=about.image_url,
        spotify_url=SPOTIFY_TRACK_URL + track.spotify_id if track.spotify_id else track.spotify_url,
        metadata_source=track.metadata_source,
        origins=tuple(sorted(o.origin for o in track.origins)),
        verdict=rating.verdict if rating else Verdict.UNRATED,
        score=rating.score if rating else None,
        comment=rating.comment if rating else None,
        rated_at=rating.rated_at if rating and rating.verdict is not Verdict.UNRATED else None,
        tags=tuple(link.tag.name for link in links),
        tag_ids=tuple(link.tag_id for link in links),
        tags_reviewed=track.tags_reviewed_at is not None,
        created_at=track.created_at,
        named=about.named,
    )


# --- Service --------------------------------------------------------------


class LibraryService:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._tracks = TrackRepository(session)
        self._artists = ArtistRepository(session)
        self._albums = AlbumRepository(session)
        self._tags = TagRepository(session)

    # Tracks ---------------------------------------------------------------

    def add_manual_track(self, data: ManualTrackInput) -> AddTrackResult:
        """Register a track by hand. Exact duplicates are rejected; near matches are reported."""
        key = track_key(data.title, data.primary_artist)
        library = self.list_tracks()
        same = next((t.id for t in library if track_key(t.title, t.primary_artist) == key), None)
        if same is None and (row := self._tracks.get_by_key(key)) is not None:
            same = row.id
        if same is not None:
            raise DuplicateTrackError(same)

        loose = loose_track_key(data.title, data.primary_artist)
        candidates = tuple(
            t for t in library if loose_track_key(t.title, t.primary_artist) == loose
        )

        # Resolve existing rows before building the new track so autoflush never sees it half-built.
        artists = [self._get_or_create_manual_artist(n) for n in dict.fromkeys(data.artists)]
        album = self._get_or_create_manual_album(data.album, artists[0]) if data.album else None

        track = Track(
            title=data.title,
            normalized_key=key,
            metadata_source=MetadataSource.MANUAL,
            album=album,
            artist_links=[TrackArtist(artist=a, position=i) for i, a in enumerate(artists)],
            origins=[TrackOrigin(origin=TrackOriginKind.MANUAL)],
        )
        self._tracks.add(track)
        return AddTrackResult(track=self.get_track(track.id), possible_duplicates=candidates)

    def get_track(self, track_id: int) -> TrackSummary:
        return self._summary(self._require_track(track_id))

    def list_tracks(self, track_filter: TrackFilter | None = None) -> list[TrackSummary]:
        copies = read_copies(self._session)
        summaries = [summarize(t, copies) for t in self._tracks.list_all()]
        if track_filter is None:
            return summaries
        return [s for s in summaries if track_filter.matches(s)]

    def delete_track(self, track_id: int) -> None:
        """Deletes the track with its rating, history and tag links. Tags themselves remain."""
        self._tracks.delete(self._require_track(track_id))

    # Ratings --------------------------------------------------------------

    def rate_track(self, track_id: int, data: RatingInput) -> TrackSummary:
        track = self._require_track(track_id)
        now = utc_now()
        rating = track.rating
        if rating is None:
            rating = TrackRating(verdict=data.verdict, rated_at=now)
            track.rating = rating
            changed = data.verdict is not Verdict.UNRATED or data.score is not None
        else:
            changed = rating.verdict is not data.verdict or rating.score != data.score
            if rating.verdict is not data.verdict:
                rating.rated_at = now
        rating.verdict = data.verdict
        rating.score = data.score
        rating.comment = data.comment
        if changed:
            track.rating_events.append(
                RatingEvent(verdict=data.verdict, score=data.score, occurred_at=now)
            )
        self._session.flush()
        return self._summary(track)

    def clear_rating(self, track_id: int) -> TrackSummary:
        """Removes the current rating. The history keeps an 'unrated' entry."""
        track = self._require_track(track_id)
        if track.rating is not None:
            track.rating = None
            track.rating_events.append(RatingEvent(verdict=Verdict.UNRATED, occurred_at=utc_now()))
            self._session.flush()
        return self._summary(track)

    # Tags -----------------------------------------------------------------

    def list_tags(self) -> list[TagSummary]:
        return [
            TagSummary(
                id=t.id, name=t.name, description=t.description, track_count=len(t.track_links)
            )
            for t in self._tags.list_all()
        ]

    def create_tag(self, data: TagInput) -> TagSummary:
        self._ensure_tag_name_available(data.name)
        tag = self._tags.add(Tag(name=data.name, description=data.description))
        return TagSummary(id=tag.id, name=tag.name, description=tag.description, track_count=0)

    def update_tag(self, tag_id: int, data: TagInput) -> TagSummary:
        tag = self._require_tag(tag_id)
        self._ensure_tag_name_available(data.name, ignore_id=tag_id)
        tag.name = data.name
        tag.description = data.description
        self._session.flush()
        return TagSummary(
            id=tag.id, name=tag.name, description=tag.description, track_count=len(tag.track_links)
        )

    def merge_tags(self, source_id: int, target_id: int) -> TagSummary:
        """Moves every track from `source` to `target`, then deletes `source`."""
        if source_id == target_id:
            raise TagConflictError("同じタグには統合できません")
        source = self._require_tag(source_id)
        target = self._require_tag(target_id)
        already = {link.track_id for link in target.track_links}
        for link in list(source.track_links):
            if link.track_id not in already:
                target.track_links.append(TrackTag(track_id=link.track_id))
        self._tags.delete(source)
        self._session.refresh(target)
        return TagSummary(
            id=target.id,
            name=target.name,
            description=target.description,
            track_count=len(target.track_links),
        )

    def delete_tag(self, tag_id: int) -> None:
        self._tags.delete(self._require_tag(tag_id))

    def set_track_tags(
        self, track_id: int, tag_ids: Iterable[int], *, reviewed: bool | None = None
    ) -> TrackSummary:
        """Replace a track's tags.

        `reviewed=True` records that the user considered every tag for this track, so a
        missing tag can be read as "does not apply". `None` leaves the flag unchanged.
        """
        track = self._require_track(track_id)
        wanted = set(tag_ids)
        tags = self._tags.get_many(sorted(wanted))
        missing = wanted - {t.id for t in tags}
        if missing:
            raise NotFoundError(f"タグが見つかりません: {sorted(missing)}")

        current = {link.tag_id for link in track.tag_links}
        track.tag_links = [link for link in track.tag_links if link.tag_id in wanted]
        track.tag_links.extend(TrackTag(tag=t) for t in tags if t.id not in current)
        if reviewed is True:
            track.tags_reviewed_at = utc_now()
        elif reviewed is False:
            track.tags_reviewed_at = None
        self._session.flush()
        self._session.refresh(track)
        return self._summary(track)

    # Rating queue ---------------------------------------------------------

    def next_in_queue(self, skip_ids: Sequence[int] = ()) -> TrackSummary | None:
        """Oldest unrated track, excluding the ones skipped in this session."""
        skipped = set(skip_ids)
        for track in self.list_tracks():
            if not track.is_rated and track.id not in skipped:
                return track
        return None

    def queue_size(self) -> int:
        return sum(1 for t in self.list_tracks() if not t.is_rated)

    def submit_queue_item(
        self, track_id: int, rating: RatingInput, tag_ids: Iterable[int]
    ) -> TrackSummary:
        """Rate and tag in one step; the tags count as reviewed."""
        self.rate_track(track_id, rating)
        return self.set_track_tags(track_id, tag_ids, reviewed=True)

    # Helpers --------------------------------------------------------------

    def _summary(self, track: Track) -> TrackSummary:
        ids = [track.spotify_id] if track.spotify_id else []
        return summarize(track, read_copies(self._session, ids))

    def _require_track(self, track_id: int) -> Track:
        track = self._tracks.get(track_id)
        if track is None:
            raise NotFoundError(f"楽曲が見つかりません: {track_id}")
        return track

    def _require_tag(self, tag_id: int) -> Tag:
        tag = self._tags.get(tag_id)
        if tag is None:
            raise NotFoundError(f"タグが見つかりません: {tag_id}")
        return tag

    def _ensure_tag_name_available(self, name: str, ignore_id: int | None = None) -> None:
        wanted = normalize_text(name)
        for tag in self._tags.list_all():
            if tag.id != ignore_id and normalize_text(tag.name) == wanted:
                raise TagConflictError(f"同じ名前のタグがあります: {tag.name}")

    def _get_or_create_manual_artist(self, name: str) -> Artist:
        normalized = normalize_text(name)
        existing = self._artists.find_manual(normalized)
        if existing is not None:
            return existing
        return Artist(name=name, normalized_name=normalized, metadata_source=MetadataSource.MANUAL)

    def _get_or_create_manual_album(self, title: str, primary_artist: Artist) -> Album:
        if primary_artist.id is not None:
            existing = self._albums.find_for_artist(title, primary_artist.id)
            if existing is not None:
                return existing
        return Album(title=title, metadata_source=MetadataSource.MANUAL)
