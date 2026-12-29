"""What to listen to next: an endless list that needs no ratings to start.

Most songs come from outside the library. Spotify offers this app no recommendations or
related artists, so the app searches by artist instead: artists the user likes, guests on
songs they know, and artists they have in the library but have not rated. Unrated library
songs fill the rest, and alone make up the list while Spotify is not connected.

Every rating sharpens the choice: artists of liked songs are searched first, those of
disliked songs never. A station narrows the list to one tag. Its artists come from the
user's tags, its genres from Gemini's hypotheses.

Spotify's Developer Policy sets the limits:
- III.14: no AI chooses songs, and nothing found here is sent to one.
- III.13 forbids analyzing Spotify Content. So nothing is counted, scored or stored per
  artist, album or genre. The starting point is always one song the user rated or tagged;
  its artist is only looked up, to search for more.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, tzinfo
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.base import utc_now
from music_taste.database.models import (
    Artist,
    CheckVerdict,
    DailyTrack,
    TrackOriginKind,
    Verdict,
)
from music_taste.schemas.library import RatingInput
from music_taste.schemas.spotify import SpotifyTrack
from music_taste.services.hypothesis.rules import Direction
from music_taste.services.hypothesis.service import HypothesisService
from music_taste.services.library import LibraryService, NotFoundError, TrackSummary
from music_taste.services.spotify.client import SEARCH_LIMIT_MAX, SpotifyClient
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyError,
    SpotifyResponseError,
)
from music_taste.services.spotify.importer import SpotifyImporter
from music_taste.utils.normalize import loose_track_key, normalize_text

PAGE_SIZE = 8
NEW_SONGS = 6  # of a page, while there are enough of both kinds
MAX_PER_ARTIST = 2
MAX_STATIONS = 7
# Each search is one request to Spotify, repeated ones within a day come from the cache.
MAX_SEARCHES = 6
PER_SEARCH = 2

LIKED_ARTIST = "好きなアーティスト"
_TRACK_URL = "https://open.spotify.com/track/"

SpotifyState = Literal["ok", "disconnected", "unavailable"]


class NextSong(BaseModel):
    spotify_id: str
    spotify_url: str
    title: str
    artists: list[str]
    image_url: str | None
    # None: not in the library yet. Rating it adds it.
    track_id: int | None
    verdict: Verdict
    reason: str | None


class Station(BaseModel):
    id: str
    label: str
    # What Gemini supposes about these tags, if it was asked.
    hypothesis: str | None


class NextPage(BaseModel):
    songs: list[NextSong]
    stations: list[Station]
    spotify: SpotifyState


@dataclass(frozen=True)
class _Seed:
    """One search, and which of its results count."""

    query: str
    reason: str
    artist: str | None = None
    artist_spotify_id: str | None = None

    def matches(self, track: SpotifyTrack) -> bool:
        # Searching for an artist also finds covers, tributes and similar names.
        if self.artist is None:
            return True
        if self.artist_spotify_id is not None:
            return any(a.id == self.artist_spotify_id for a in track.artists)
        wanted = normalize_text(self.artist)
        return any(normalize_text(a.name) == wanted for a in track.artists)


@dataclass(frozen=True)
class _Tuned:
    """A station with what it takes to fill it."""

    station: Station
    tag_ids: frozenset[int]
    genres: tuple[str, ...] = ()


class _Taste:
    """The library, seen through the user's own verdicts and tags."""

    def __init__(self, tracks: list[TrackSummary]) -> None:
        self.tracks = tracks
        self.liked = [t for t in tracks if t.verdict is Verdict.LIKE]
        self.liked_artists = {t.artist_ids[0] for t in self.liked if t.artist_ids}
        self.disliked_artists = {
            t.artist_ids[0] for t in tracks if t.verdict is Verdict.DISLIKE and t.artist_ids
        } - self.liked_artists

    def by_liked(self, track: TrackSummary) -> bool:
        return bool(track.artist_ids) and track.artist_ids[0] in self.liked_artists

    def by_disliked(self, track: TrackSummary) -> bool:
        return bool(track.artist_ids) and track.artist_ids[0] in self.disliked_artists


class NextService:
    def __init__(self, session: Session, thresholds: AnalysisThresholds, zone: tzinfo) -> None:
        self._session = session
        self._library = LibraryService(session)
        self._hypotheses = HypothesisService(session, thresholds)
        self._zone = zone

    def page(
        self,
        client: SpotifyClient | None,
        *,
        station: str | None = None,
        seen: Collection[str] = (),
        now: datetime | None = None,
    ) -> NextPage:
        """The next songs, without the ones the page has shown already (`seen`, Spotify IDs)."""
        day = (now or utc_now()).astimezone(self._zone).date()
        taste = _Taste(self._library.list_tracks())
        stations = self._stations(taste)
        tuned = next((s for s in stations if s.station.id == station), None)
        if station is not None and tuned is None:
            raise NotFoundError(f"見つかりません: {station}")
        # The same choice for the same visit, another one for the next page and the next day.
        rng = random.Random(f"{day}/{station}/{len(seen)}")  # noqa: S311  (not for security)

        known = self._known(taste, day, tuned, set(seen), rng)
        fresh, state = self._fresh(client, taste, tuned, set(seen), rng)
        return NextPage(
            songs=_mix(fresh, known) or ([] if tuned else _again(taste, set(seen))),
            # Without Spotify a station would soon run dry.
            stations=[s.station for s in stations] if state == "ok" else [],
            spotify=state,
        )

    def answer(
        self, client: SpotifyClient | None, spotify_id: str, verdict: Verdict | None
    ) -> NextSong:
        """Rates a song and adds it to the library if it is not there. None takes it back."""
        track_id = self._track_id(spotify_id)
        if track_id is None:
            if client is None:
                raise SpotifyAuthError("Spotify にログインしていません。")
            imported = SpotifyImporter(self._session).import_tracks(
                [client.get_track(spotify_id)], TrackOriginKind.SEARCH
            )
            if not imported.track_ids:
                raise SpotifyResponseError
            track_id = imported.track_ids[0]
        if verdict is None:
            return _from_library(self._library.clear_rating(track_id), None)
        before = self._library.get_track(track_id)
        # A score belongs to the verdict it was given with; the comment stays.
        score = before.score if before.verdict is verdict else None
        rated = self._library.rate_track(
            track_id, RatingInput(verdict=verdict, score=score, comment=before.comment)
        )
        return _from_library(rated, None)

    # Stations -------------------------------------------------------------

    def _stations(self, taste: _Taste) -> list[_Tuned]:
        """Gemini's hypotheses that may hold, then the tags of liked songs."""
        tuned: list[_Tuned] = []
        taken: set[frozenset[int]] = set()
        open_verdicts = (CheckVerdict.SUPPORTED, CheckVerdict.INCONCLUSIVE)
        views = [
            v
            for v in self._hypotheses.list_active()
            if v.direction is Direction.HIGHER and v.judgement.verdict in open_verdicts
        ]
        views.sort(key=lambda v: v.judgement.verdict is not CheckVerdict.SUPPORTED)
        for v in views:
            tag_ids = frozenset(v.tag_ids)
            if tag_ids in taken:
                continue
            taken.add(tag_ids)
            station = Station(id=f"h{v.id}", label=" + ".join(v.tags), hypothesis=v.title)
            tuned.append(_Tuned(station, tag_ids, tuple(v.genres)))

        likes: Counter[int] = Counter()
        dislikes: Counter[int] = Counter()
        for t in taste.tracks:
            if t.verdict is Verdict.LIKE:
                likes.update(t.tag_ids)
            elif t.verdict is Verdict.DISLIKE:
                dislikes.update(t.tag_ids)
        tags = [
            t
            for t in self._library.list_tags()
            if likes[t.id] > dislikes[t.id] and frozenset({t.id}) not in taken
        ]
        tags.sort(key=lambda t: (dislikes[t.id] - likes[t.id], t.name))
        tuned += [
            _Tuned(Station(id=f"t{t.id}", label=t.name, hypothesis=None), frozenset({t.id}))
            for t in tags
        ]
        return tuned[:MAX_STATIONS]

    # Songs in the library ---------------------------------------------------

    def _known(
        self,
        taste: _Taste,
        day: date,
        tuned: _Tuned | None,
        seen: set[str],
        rng: random.Random,
    ) -> list[NextSong]:
        """Unrated songs, the most promising first, today's record last."""
        waiting = [
            t
            for t in taste.tracks
            if not t.is_rated and _spotify_id(t) and _spotify_id(t) not in seen
        ]
        rng.shuffle(waiting)
        if tuned is not None:
            artists = _station_artists(taste, tuned.tag_ids)
            tagged = [t for t in waiting if tuned.tag_ids.issubset(t.tag_ids)]
            # A reviewed song without the tag is known not to have it.
            likely = [
                t
                for t in waiting
                if not t.tags_reviewed and t.artist_ids and t.artist_ids[0] in artists
            ]
            return [_from_library(t, None) for t in dict.fromkeys([*tagged, *likely])]

        liked_tags = {i for t in taste.liked for i in t.tag_ids}

        def reason(track: TrackSummary) -> str | None:
            shared = zip(track.tag_ids, track.tags, strict=True)
            tags = " ".join(f"#{name}" for i, name in shared if i in liked_tags)
            return tags or (LIKED_ARTIST if taste.by_liked(track) else None)

        songs = [(t, reason(t)) for t in waiting]
        songs.sort(
            key=lambda s: (
                not liked_tags.intersection(s[0].tag_ids),
                not taste.by_liked(s[0]),
                taste.by_disliked(s[0]),
            )
        )
        on_record = set(
            self._session.scalars(select(DailyTrack.track_id).where(DailyTrack.day == day))
        )
        songs.sort(key=lambda s: s[0].id in on_record)
        return [_from_library(t, why) for t, why in songs]

    # Songs outside the library ----------------------------------------------

    def _fresh(
        self,
        client: SpotifyClient | None,
        taste: _Taste,
        tuned: _Tuned | None,
        seen: set[str],
        rng: random.Random,
    ) -> tuple[list[NextSong], SpotifyState]:
        if client is None:
            return [], "disconnected"
        have = {_spotify_id(t) for t in taste.tracks} | seen
        # Another release of a song the user has is not a new song.
        titles = {loose_track_key(t.title, t.primary_artist) for t in taste.tracks}
        disliked = {normalize_text(t.primary_artist) for t in taste.tracks if taste.by_disliked(t)}
        songs: list[NextSong] = []
        searches = 0
        try:
            for seed in self._seeds(taste, tuned, rng):
                found = 0
                for offset in (0, SEARCH_LIMIT_MAX):
                    if searches == MAX_SEARCHES or len(songs) >= PAGE_SIZE:
                        return songs, "ok"
                    searches += 1
                    results = client.search_tracks(seed.query, offset=offset).items
                    for track in results:
                        artist = track.artists[0].name if track.artists else ""
                        key = loose_track_key(track.name, artist)
                        if (
                            found == PER_SEARCH
                            or track.id is None
                            or track.id in have
                            or key in titles
                            or normalize_text(artist) in disliked
                            or not seed.matches(track)
                        ):
                            continue
                        have.add(track.id)
                        titles.add(key)
                        found += 1
                        songs.append(_from_spotify(track, track.id, seed.reason))
                    if found == PER_SEARCH or len(results) < SEARCH_LIMIT_MAX:
                        break
        except SpotifyAuthError:
            return songs, "disconnected"
        except SpotifyError:
            return songs, "unavailable"
        return songs, "ok"

    def _seeds(self, taste: _Taste, tuned: _Tuned | None, rng: random.Random) -> Iterator[_Seed]:
        spotify_ids: dict[int, str | None] = {
            row.id: row.spotify_id
            for row in self._session.execute(select(Artist.id, Artist.spotify_id))
        }

        def by_artist(artist_id: int, name: str, reason: str) -> _Seed:
            quoted = name.replace('"', " ")
            return _Seed(f'artist:"{quoted}"', reason, name, spotify_ids.get(artist_id))

        main: dict[int, str] = {}
        guests: dict[int, tuple[str, str]] = {}  # artist -> name, song they are on
        for t in taste.tracks:
            if t.artist_ids:
                main.setdefault(t.artist_ids[0], t.artists[0])
        for t in taste.tracks:
            if t.verdict in (Verdict.LIKE, Verdict.UNRATED) and not taste.by_disliked(t):
                for artist_id, name in zip(t.artist_ids[1:], t.artists[1:], strict=True):
                    if artist_id not in main:
                        guests.setdefault(artist_id, (name, t.title))

        if tuned is not None:
            for genre in rng.sample(tuned.genres, len(tuned.genres)):
                yield _Seed(f'genre:"{genre}"', genre)
            artists = sorted(_station_artists(taste, tuned.tag_ids))
            rng.shuffle(artists)
            for artist_id in artists:
                yield by_artist(artist_id, main[artist_id], tuned.station.label)
            return

        # Drawn song by song, so an artist with many liked songs tends to come early.
        liked_songs = [t for t in taste.liked if t.artist_ids]
        rng.shuffle(liked_songs)
        liked = list(dict.fromkeys(t.artist_ids[0] for t in liked_songs))
        rated = taste.liked_artists | taste.disliked_artists
        unknown = [a for a in main if a not in rated]
        rng.shuffle(unknown)
        guest_ids = list(guests)
        rng.shuffle(guest_ids)
        yield from _take_turns(
            (by_artist(a, main[a], LIKED_ARTIST) for a in liked),
            (by_artist(a, guests[a][0], f"「{guests[a][1]}」に参加") for a in guest_ids),
            (by_artist(a, main[a], "ライブラリのアーティスト") for a in unknown),
        )

    def _track_id(self, spotify_id: str) -> int | None:
        return next(
            (t.id for t in self._library.list_tracks() if _spotify_id(t) == spotify_id), None
        )


def _station_artists(taste: _Taste, tag_ids: frozenset[int]) -> set[int]:
    """Main artists of songs with these tags, unless the user dislikes them."""
    return {
        t.artist_ids[0]
        for t in taste.tracks
        if t.artist_ids
        and t.verdict is not Verdict.DISLIKE
        and tag_ids.issubset(t.tag_ids)
        and not taste.by_disliked(t)
    }


def _take_turns[T](*sources: Iterable[T]) -> Iterator[T]:
    """One from each in turn until all are used up."""
    waiting = [iter(s) for s in sources]
    while waiting:
        for source in list(waiting):
            try:
                yield next(source)
            except StopIteration:
                waiting.remove(source)


def _mix(fresh: Sequence[NextSong], known: Sequence[NextSong]) -> list[NextSong]:
    """A page that starts with a new song; whichever kind runs short, the other fills in."""
    ordered: list[NextSong] = []
    n_known = min(len(known), max(PAGE_SIZE - NEW_SONGS, PAGE_SIZE - len(fresh)))
    lead = _spread(fresh, PAGE_SIZE - n_known)
    rest = _spread(known, PAGE_SIZE - len(lead))
    step = max(1, len(lead) // max(1, len(rest)))
    while lead or rest:
        ordered += lead[:step]
        lead = lead[step:]
        ordered += rest[:1]
        rest = rest[1:]
    return ordered


def _spread(songs: Sequence[NextSong], limit: int) -> list[NextSong]:
    """The first ones, at most two per artist while there are others."""
    taken: list[NextSong] = []
    held: list[NextSong] = []
    per_artist: Counter[str] = Counter()
    for song in songs:
        artist = song.artists[0] if song.artists else ""
        if per_artist[artist] < MAX_PER_ARTIST:
            per_artist[artist] += 1
            taken.append(song)
        else:
            held.append(song)
    return [*taken, *held][:limit]


def _again(taste: _Taste, seen: set[str]) -> list[NextSong]:
    """Nothing new anywhere: the songs the user liked, the ones rated longest ago first."""
    rated = [
        t
        for t in taste.tracks
        if t.verdict in (Verdict.LIKE, Verdict.NEUTRAL)
        and _spotify_id(t)
        and _spotify_id(t) not in seen
    ]
    rated.sort(key=lambda t: (t.verdict is not Verdict.LIKE, t.rated_at or t.created_at))
    return _spread([_from_library(t, "もう一度") for t in rated], PAGE_SIZE)


def _spotify_id(track: TrackSummary) -> str | None:
    url = track.spotify_url or ""
    return url.removeprefix(_TRACK_URL).split("?")[0] if url.startswith(_TRACK_URL) else None


def _from_library(track: TrackSummary, reason: str | None) -> NextSong:
    return NextSong(
        spotify_id=_spotify_id(track) or "",
        spotify_url=track.spotify_url or "",
        title=track.title,
        artists=list(track.artists),
        image_url=track.image_url,
        track_id=track.id,
        verdict=track.verdict,
        reason=reason,
    )


def _from_spotify(track: SpotifyTrack, spotify_id: str, reason: str) -> NextSong:
    return NextSong(
        spotify_id=spotify_id,
        spotify_url=_TRACK_URL + spotify_id,
        title=track.name,
        artists=[a.name for a in track.artists],
        image_url=track.album.best_image_url(640) if track.album else None,
        track_id=None,
        verdict=Verdict.UNRATED,
        reason=reason,
    )
