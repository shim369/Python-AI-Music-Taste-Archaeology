"""The record of the day: a few songs chosen by the app, to listen to one after another.

The songs are chosen on the first visit of a day and stored, so the record does not change
until the next one. No AI is involved, and nothing here is sent to Gemini.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timedelta, tzinfo

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.base import utc_now
from music_taste.database.models import DailyTrack, Verdict
from music_taste.schemas.library import RatingInput
from music_taste.services.hypothesis.service import HypothesisService
from music_taste.services.library import LibraryService, NotFoundError, TrackSummary

RECORD_SIZE = 6
MAX_PER_ARTIST = 2
# A song that was left unrated on a record waits this long before it is offered again,
# unless there is nothing else.
REST_DAYS = 14

LABEL_ARTIST = "好きなアーティスト"
LABEL_WAITING = "評価待ち"
LABEL_AGAIN = "もう一度"

_PLAYABLE = "https://open.spotify.com/track/"


class DailySong(BaseModel):
    track: TrackSummary
    label: str
    # Rated on this record, as opposed to some time before.
    answered: bool


class DailyRecord(BaseModel):
    day: date
    songs: list[DailySong]


class DailyService:
    def __init__(self, session: Session, thresholds: AnalysisThresholds, zone: tzinfo) -> None:
        self._session = session
        self._library = LibraryService(session)
        self._hypotheses = HypothesisService(session, thresholds)
        self._zone = zone

    def today(self, now: datetime | None = None) -> DailyRecord:
        """Today's record, chosen now if this is the first visit of the day.

        A short record is filled up as soon as the library has more songs for it.
        """
        day = (now or utc_now()).astimezone(self._zone).date()
        rows = self._rows(day)
        if len(rows) < RECORD_SIZE:
            self._press(day, rows)
            rows = self._rows(day)
        tracks = {t.id: t for t in self._library.list_tracks()}
        return DailyRecord(
            day=day,
            songs=[
                DailySong(track=tracks[r.track_id], label=r.label, answered=bool(r.answered_at))
                for r in rows
            ],
        )

    def answer(self, track_id: int, verdict: Verdict) -> DailySong:
        """Rates a song on its latest record; a page left open past midnight still works."""
        row = self._session.scalar(
            select(DailyTrack)
            .where(DailyTrack.track_id == track_id)
            .order_by(DailyTrack.day.desc())
            .limit(1)
        )
        if row is None:
            raise NotFoundError(f"今日の盤にない曲です: {track_id}")
        before = self._library.get_track(track_id)
        # A score belongs to the verdict it was given with; the comment stays.
        score = before.score if before.verdict is verdict else None
        track = self._library.rate_track(
            track_id, RatingInput(verdict=verdict, score=score, comment=before.comment)
        )
        row.answered_at = utc_now()
        self._session.flush()
        return DailySong(track=track, label=row.label, answered=True)

    def _rows(self, day: date) -> Sequence[DailyTrack]:
        stmt = select(DailyTrack).where(DailyTrack.day == day).order_by(DailyTrack.position)
        return self._session.scalars(stmt).all()

    def _press(self, day: date, rows: Sequence[DailyTrack]) -> None:
        start = max((r.position for r in rows), default=-1) + 1
        chosen = self._choose(day, {r.track_id for r in rows})
        try:
            with self._session.begin_nested():
                self._session.add_all(
                    DailyTrack(day=day, position=start + i, track_id=track.id, label=label)
                    for i, (track, label) in enumerate(chosen)
                )
        except IntegrityError:
            # Another request pressed the same record a moment earlier: that one counts.
            self._session.expire_all()

    def _choose(self, day: date, on_record: set[int]) -> list[tuple[TrackSummary, str]]:
        """In this order: the picks, liked artists, any unrated song, songs liked long ago."""
        library = self._library.list_tracks()
        playable = [t for t in library if (t.spotify_url or "").startswith(_PLAYABLE)]
        by_id = {t.id: t for t in playable}
        wanted = RECORD_SIZE - len(on_record)
        since = day - timedelta(days=REST_DAYS)
        resting = {
            track_id: last
            for track_id, last in self._session.execute(
                select(DailyTrack.track_id, func.max(DailyTrack.day))
                .where(DailyTrack.day >= since, DailyTrack.day < day)
                .group_by(DailyTrack.track_id)
            )
        }
        unplayable = {t.id for t in library} - by_id.keys()
        picks = [
            (by_id[p.track.id], " ".join(f"#{name}" for name in p.tags))
            for p in self._hypotheses.pick(
                limit=wanted, skip=resting.keys() | on_record | unplayable
            )
        ]

        # The same order all day, another one tomorrow.
        shuffled = list(playable)
        random.Random(day.toordinal()).shuffle(shuffled)  # noqa: S311  (not for security)
        likes = Counter(t.primary_artist for t in library if t.verdict is Verdict.LIKE)
        dislikes = Counter(t.primary_artist for t in library if t.verdict is Verdict.DISLIKE)
        unrated = [t for t in shuffled if not t.is_rated]
        unknown = [t for t in unrated if not likes[t.primary_artist]]
        unknown.sort(key=lambda t: dislikes[t.primary_artist] > 0)  # disliked artists last
        liked = sorted(
            (t for t in playable if t.verdict is Verdict.LIKE),
            key=lambda t: t.rated_at or t.created_at,
        )
        waiting: list[tuple[TrackSummary, str]] = [
            *((t, LABEL_ARTIST) for t in unrated if likes[t.primary_artist] > 0),
            *((t, LABEL_WAITING) for t in unknown),
            *((t, LABEL_AGAIN) for t in liked),
        ]
        fresh = [x for x in waiting if x[0].id not in resting]
        # Too few songs for a rest: the ones that were on a record longest ago come first.
        rested = [x for x in waiting if x[0].id in resting]
        rested.sort(key=lambda x: resting[x[0].id])
        return self._take([*picks, *fresh, *rested], wanted, on_record, by_id)

    @staticmethod
    def _take(
        candidates: Iterable[tuple[TrackSummary, str]],
        wanted: int,
        on_record: set[int],
        by_id: dict[int, TrackSummary],
    ) -> list[tuple[TrackSummary, str]]:
        """The first `wanted` candidates, at most two per artist while others are left."""
        taken = set(on_record)
        per_artist = Counter(by_id[i].primary_artist for i in on_record if i in by_id)
        chosen: list[tuple[TrackSummary, str]] = []
        candidates = list(candidates)
        for strict in (True, False):
            for track, label in candidates:
                if len(chosen) == wanted:
                    return chosen
                if track.id in taken:
                    continue
                if strict and per_artist[track.primary_artist] >= MAX_PER_ARTIST:
                    continue
                taken.add(track.id)
                per_artist[track.primary_artist] += 1
                chosen.append((track, label))
        return chosen
