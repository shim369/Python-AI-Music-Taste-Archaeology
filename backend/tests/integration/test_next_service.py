from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import cast
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.models import (
    Artist,
    DailyTrack,
    Hypothesis,
    HypothesisSource,
    MetadataSource,
    Track,
    TrackArtist,
    Verdict,
)
from music_taste.schemas.library import RatingInput, TagInput
from music_taste.schemas.spotify import SpotifyTrack, TrackPage
from music_taste.services.library import LibraryService, NotFoundError
from music_taste.services.next.service import MAX_SEARCHES, PAGE_SIZE, NextPage, NextService
from music_taste.services.spotify.client import SpotifyClient
from music_taste.services.spotify.errors import SpotifyAuthError, SpotifyRateLimitError
from tests.spotify_data import track_json

NOW = datetime(2026, 12, 29, 3, 0, tzinfo=UTC)
Results = Callable[[str], list[SpotifyTrack]]


def found(n: str, *artists: str, title: str = "") -> SpotifyTrack:
    return SpotifyTrack.model_validate(
        track_json(n, title or f"新曲{n}", artists=tuple((f"id{a}", a) for a in artists))
    )


def by_the_artist(query: str) -> list[SpotifyTrack]:
    """Three songs by whoever is searched for."""
    name = query.split('"')[1]
    return [found(f"{abs(hash(name))}x{i}", name) for i in range(3)]


class FakeSpotify:
    def __init__(self, results: Results = by_the_artist, error: Exception | None = None) -> None:
        self.queries: list[str] = []
        self._results = results
        self._error = error

    def search_tracks(self, query: str, *, offset: int = 0) -> TrackPage:
        self.queries.append(query)
        if self._error:
            raise self._error
        return TrackPage(items=[] if offset else self._results(query))


def add(session: Session, n: int, *artists: str) -> int:
    links = []
    for position, name in enumerate(artists or (f"歌手{n}",)):
        row = session.scalar(select(Artist).where(Artist.name == name)) or Artist(
            name=name,
            normalized_name=name,
            spotify_id=f"id{name}",
            metadata_source=MetadataSource.SPOTIFY,
        )
        links.append(TrackArtist(artist=row, position=position))
    track = Track(
        title=f"曲{n}",
        normalized_key=f"曲{n}",
        metadata_source=MetadataSource.SPOTIFY,
        spotify_id=f"s{n}",
        spotify_url=f"https://open.spotify.com/track/s{n}",
        artist_links=links,
    )
    session.add(track)
    session.flush()
    return track.id


def rate(session: Session, track_id: int, verdict: Verdict = Verdict.LIKE, *tags: int) -> None:
    library = LibraryService(session)
    library.rate_track(track_id, RatingInput(verdict=verdict))
    if tags:
        library.set_track_tags(track_id, tags, reviewed=True)


def page(session: Session, spotify: FakeSpotify | None = None, **options: object) -> NextPage:
    service = NextService(session, AnalysisThresholds(), ZoneInfo("Asia/Tokyo"))
    return service.page(cast(SpotifyClient | None, spotify), now=NOW, **options)  # type: ignore[arg-type]


def queried(spotify: FakeSpotify) -> list[str]:
    return [q.split('"')[1] for q in spotify.queries]


def test_an_empty_library_has_nothing_to_start_from(session: Session) -> None:
    spotify = FakeSpotify()
    assert page(session, spotify).songs == []
    assert spotify.queries == []


@pytest.mark.parametrize("n", [1, 3, 20])
def test_songs_without_a_single_rating_or_tag(session: Session, n: int) -> None:
    for i in range(n):
        add(session, i)

    connected = page(session, FakeSpotify())
    offline = page(session)

    assert connected.songs[0].track_id is None  # starts with a song the user does not have
    assert any(s.track_id is not None for s in connected.songs)
    assert len(offline.songs) == min(n, PAGE_SIZE)
    assert (connected.spotify, offline.spotify) == ("ok", "disconnected")


def test_the_page_is_full_and_mixes_new_songs_with_the_library(session: Session) -> None:
    for i in range(20):
        add(session, i)
    songs = page(session, FakeSpotify()).songs
    assert len(songs) == len({s.spotify_id for s in songs}) == PAGE_SIZE
    assert sum(1 for s in songs if s.track_id is None) == 6


def test_artists_of_liked_songs_come_first_and_disliked_ones_never(session: Session) -> None:
    for i in range(6):
        add(session, i)
    rate(session, add(session, 10, "好きな人", "客演"))
    rate(session, add(session, 11, "苦手な人", "苦手な客演"), Verdict.DISLIKE)
    add(session, 12, "苦手な人")

    spotify = FakeSpotify()
    songs = page(session, spotify).songs

    assert queried(spotify)[:2] == ["好きな人", "客演"]
    assert not {"苦手な人", "苦手な客演"} & set(queried(spotify))
    assert [s.reason for s in songs if s.track_id is None][:3] == [
        "好きなアーティスト",
        "好きなアーティスト",
        "「曲10」に参加",
    ]
    offline = page(session).songs
    assert offline[-1].artists == ["苦手な人"]


def test_covers_known_songs_and_other_releases_are_not_new(session: Session) -> None:
    add(session, 1, "歌手")

    def results(_: str) -> list[SpotifyTrack]:
        return [
            found("a", "カバーの人"),
            found("s1", "歌手"),
            found("b", "歌手", title="曲1 - Remastered 2020"),
            found("c", "歌手", title="別の曲"),
            found("d", "歌手", title="別の曲 (Live)"),
        ]

    songs = page(session, FakeSpotify(results)).songs
    assert [s.spotify_id for s in songs] == ["c", "s1"]


def test_what_was_shown_does_not_come_back(session: Session) -> None:
    for i in range(30):
        add(session, i)
    seen: list[str] = []
    for _ in range(4):
        songs = page(session, FakeSpotify(), seen=seen).songs
        assert not {s.spotify_id for s in songs} & set(seen)
        seen += [s.spotify_id for s in songs]
    assert len(seen) == 4 * PAGE_SIZE


def test_searches_are_limited(session: Session) -> None:
    for i in range(50):
        add(session, i)
    spotify = FakeSpotify(lambda _: [])
    songs = page(session, spotify).songs
    assert len(spotify.queries) == MAX_SEARCHES
    assert len(songs) == PAGE_SIZE  # the library fills in


@pytest.mark.parametrize(
    ("error", "state"),
    [
        (SpotifyAuthError("x"), "disconnected"),
        (SpotifyRateLimitError(5, quota_exceeded=True), "unavailable"),
    ],
)
def test_the_library_stands_in_when_spotify_fails(
    session: Session, error: Exception, state: str
) -> None:
    add(session, 1)
    result = page(session, FakeSpotify(error=error))
    assert [s.spotify_id for s in result.songs] == ["s1"]
    assert result.spotify == state
    assert result.stations == []


def test_todays_record_comes_last(session: Session) -> None:
    ids = [add(session, i) for i in range(10)]
    session.add_all(
        DailyTrack(day=date(2026, 12, 29), position=p, track_id=i, label="x")
        for p, i in enumerate(ids[:6])
    )
    session.flush()
    assert {s.track_id for s in page(session).songs[:4]} == set(ids[6:])


def test_liked_songs_return_when_everything_is_rated(session: Session) -> None:
    rate(session, add(session, 1), Verdict.DISLIKE)
    rate(session, add(session, 2), Verdict.NEUTRAL)
    rate(session, add(session, 3))
    assert [s.spotify_id for s in page(session).songs] == ["s3", "s2"]


def test_one_tagged_liked_song_makes_a_station(session: Session) -> None:
    library = LibraryService(session)
    night = library.create_tag(TagInput(name="夜")).id
    loud = library.create_tag(TagInput(name="うるさい")).id
    rate(session, add(session, 1, "夜の人"), Verdict.LIKE, night)
    rate(session, add(session, 2, "別の人"), Verdict.DISLIKE, loud)
    add(session, 3, "夜の人")
    add(session, 4, "知らない人")

    [station] = page(session, FakeSpotify()).stations
    assert (station.label, station.hypothesis) == ("夜", None)

    spotify = FakeSpotify()
    songs = page(session, spotify, station=station.id).songs
    assert set(queried(spotify)) == {"夜の人"}
    assert {tuple(s.artists) for s in songs} == {("夜の人",)}
    with pytest.raises(NotFoundError):
        page(session, spotify, station="t999")


def test_a_hypothesis_adds_its_genres_to_the_station(session: Session) -> None:
    tag = LibraryService(session).create_tag(TagInput(name="哀愁")).id
    rate(session, add(session, 1), Verdict.LIKE, tag)
    session.add(
        Hypothesis(
            source=HypothesisSource.AI,
            title="哀愁のある曲を好きになりやすい",
            description="x",
            rule={
                "tag_ids": [tag],
                "metric": "like_rate",
                "direction": "higher",
                "genres": ["shoegaze"],
            },
        )
    )
    session.flush()

    [station] = page(session, FakeSpotify()).stations
    assert station.hypothesis == "哀愁のある曲を好きになりやすい"

    spotify = FakeSpotify(lambda q: [found("g1", "初めての人")] if "genre" in q else [])
    songs = page(session, spotify, station=station.id).songs
    assert spotify.queries[0] == 'genre:"shoegaze"'
    assert (songs[0].artists, songs[0].reason) == (["初めての人"], "shoegaze")
