from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.models import (
    Artist,
    DailyTrack,
    MetadataSource,
    RatingEvent,
    Track,
    TrackArtist,
    Verdict,
)
from music_taste.schemas.library import RatingInput, TagInput
from music_taste.services.daily.service import RECORD_SIZE, DailyRecord, DailyService
from music_taste.services.library import LibraryService, NotFoundError

ZONE = ZoneInfo("Asia/Tokyo")
NOON = datetime(2026, 12, 29, 3, 0, tzinfo=UTC)  # 12:00 in Tokyo


def add(session: Session, n: int, artist: str = "", *, playable: bool = True) -> int:
    name = artist or f"歌手{n}"
    row = session.scalar(select(Artist).where(Artist.name == name)) or Artist(
        name=name, normalized_name=name, metadata_source=MetadataSource.SPOTIFY
    )
    track = Track(
        title=f"曲{n}",
        normalized_key=f"曲{n}",
        metadata_source=MetadataSource.SPOTIFY,
        spotify_url=f"https://open.spotify.com/track/s{n}" if playable else None,
        artist_links=[TrackArtist(artist=row, position=0)],
    )
    session.add(track)
    session.flush()
    return track.id


def rate(session: Session, track_id: int, verdict: Verdict = Verdict.LIKE) -> None:
    LibraryService(session).rate_track(track_id, RatingInput(verdict=verdict))


def service(session: Session) -> DailyService:
    return DailyService(session, AnalysisThresholds(), ZONE)


def ids(record: DailyRecord) -> list[int]:
    return [s.track.id for s in record.songs]


def test_the_record_stays_the_same_all_day_in_tokyo(session: Session) -> None:
    for i in range(20):
        add(session, i)
    daily = service(session)

    first = daily.today(NOON)
    assert first.day == date(2026, 12, 29)
    assert len(first.songs) == RECORD_SIZE
    daily.answer(ids(first)[0], Verdict.NEUTRAL)
    add(session, 99)

    late = daily.today(datetime(2026, 12, 29, 14, 59, tzinfo=UTC))  # 23:59 in Tokyo
    assert ids(late) == ids(first)
    assert [s.answered for s in late.songs] == [True] + [False] * 5

    tomorrow = daily.today(datetime(2026, 12, 29, 15, 0, tzinfo=UTC))
    assert tomorrow.day == date(2026, 12, 30)
    # Songs passed over yesterday rest while there are others.
    assert not set(ids(tomorrow)) & set(ids(first))


def test_picks_come_first_then_liked_artists_then_the_rest(session: Session) -> None:
    library = LibraryService(session)
    tag = library.create_tag(TagInput(name="夜に聴く")).id
    for i in range(6):
        liked, other = add(session, i, "歌手A"), add(session, 100 + i, "歌手B")
        rate(session, liked)
        library.set_track_tags(liked, [tag], reviewed=True)
        rate(session, other, Verdict.DISLIKE)
        library.set_track_tags(other, [], reviewed=True)
    tagged = add(session, 200)
    library.set_track_tags(tagged, [tag])
    rate(session, add(session, 201, "歌手C"))
    by_liked_artist = add(session, 202, "歌手C")
    waiting = [add(session, 210 + i) for i in range(2)]
    add(session, 220, "歌手A", playable=False)

    songs = service(session).today(NOON).songs

    assert [(s.track.id, s.label) for s in songs[:2]] == [
        (tagged, "#夜に聴く"),
        (by_liked_artist, "好きなアーティスト"),
    ]
    assert {(s.track.id, s.label) for s in songs[2:4]} == {(i, "評価待ち") for i in waiting}
    # Nothing unrated is left, so songs liked before come back.
    assert [s.label for s in songs[4:]] == ["もう一度", "もう一度"]
    assert all(s.track.verdict is Verdict.LIKE and not s.answered for s in songs[4:])


def test_one_artist_does_not_fill_the_record_while_others_wait(session: Session) -> None:
    rate(session, add(session, 0, "歌手A"))
    for i in range(1, 11):
        add(session, i, "歌手A")
    for i in range(20, 24):
        add(session, i)

    artists = [s.track.artists[0] for s in service(session).today(NOON).songs]
    assert artists.count("歌手A") == 2


def test_artists_who_were_only_disliked_come_after_unknown_ones(session: Session) -> None:
    rate(session, add(session, 0, "歌手A"), Verdict.DISLIKE)
    disliked = add(session, 1, "歌手A")
    others = [add(session, i) for i in range(2, 7)]

    songs = ids(service(session).today(NOON))
    assert set(songs[:5]) == set(others)
    assert songs[5] == disliked


def test_an_empty_library_gives_no_songs_and_a_short_record_fills_up(session: Session) -> None:
    daily = service(session)
    add(session, 0, playable=False)
    assert daily.today(NOON).songs == []

    first = add(session, 1)
    assert ids(daily.today(NOON)) == [first]
    for i in range(2, 12):
        add(session, i)
    filled = daily.today(NOON + timedelta(hours=1))
    assert ids(filled)[0] == first
    assert len(filled.songs) == RECORD_SIZE


def test_songs_left_unrated_return_when_nothing_else_is_left(session: Session) -> None:
    only = [add(session, i) for i in range(3)]
    daily = service(session)
    assert set(ids(daily.today(NOON))) == set(only)
    assert set(ids(daily.today(NOON + timedelta(days=1)))) == set(only)


def test_a_small_library_still_gives_another_record_every_day(session: Session) -> None:
    for i in range(18):
        rate(session, add(session, i))
    daily = service(session)
    days = [set(ids(daily.today(NOON + timedelta(days=i)))) for i in range(9)]

    # All 18 songs take their turn before one comes back, without a single new rating.
    for i in range(0, 9, 3):
        assert len(days[i] | days[i + 1] | days[i + 2]) == 18


def test_answering_keeps_the_comment_and_drops_a_score_that_no_longer_fits(
    session: Session,
) -> None:
    track = add(session, 1)
    LibraryService(session).rate_track(
        track, RatingInput(verdict=Verdict.LIKE, score=5, comment="夜に")
    )
    daily = service(session)
    assert daily.today(NOON).songs[0].answered is False

    same = daily.answer(track, Verdict.LIKE)
    assert (same.answered, same.track.score, same.track.comment) == (True, 5, "夜に")
    changed = daily.answer(track, Verdict.DISLIKE)
    assert (changed.track.verdict, changed.track.score) == (Verdict.DISLIKE, None)
    assert changed.track.comment == "夜に"
    assert session.scalar(select(func.count()).select_from(RatingEvent)) == 2

    with pytest.raises(NotFoundError):
        daily.answer(add(session, 2), Verdict.LIKE)


def test_a_record_pressed_by_another_request_wins(
    session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    tracks = [add(session, i) for i in range(8)]
    daily = service(session)
    choose = daily._choose

    def slower(day: date, on_record: set[int]) -> Any:
        chosen = choose(day, on_record)
        session.add_all(
            DailyTrack(day=day, position=i, track_id=t, label="先")
            for i, t in enumerate(tracks[:RECORD_SIZE])
        )
        session.flush()
        return chosen

    monkeypatch.setattr(daily, "_choose", slower)
    assert ids(daily.today(NOON)) == tracks[:RECORD_SIZE]


def test_api(client: TestClient) -> None:
    assert client.get("/api/daily").status_code == 401
    assert client.put("/api/daily/1", json={"verdict": "like"}).status_code == 401


def test_api_signed_in(api: TestClient) -> None:
    record = api.get("/api/daily").json()
    assert record["songs"] == []
    assert date.fromisoformat(record["day"])
    assert api.put("/api/daily/1", json={"verdict": "like"}).status_code == 404
    assert api.put("/api/daily/1", json={"verdict": "unrated"}).status_code == 422
