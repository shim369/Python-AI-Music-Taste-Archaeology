from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from music_taste.config import AnalysisThresholds
from music_taste.database.models import Verdict
from music_taste.services.analysis import RatingEventRow
from music_taste.services.analysis.analyzer import monthly

T = AnalysisThresholds(bootstrap_samples=100)
TOKYO = ZoneInfo("Asia/Tokyo")


def event(
    track_id: int, verdict: Verdict, when: datetime, score: int | None = None
) -> RatingEventRow:
    return RatingEventRow(track_id=track_id, verdict=verdict, score=score, occurred_at=when)


def test_no_ratings_no_months() -> None:
    assert monthly([], set(), T, TOKYO) == []


def test_months_are_counted_in_the_configured_time_zone() -> None:
    late_night = datetime(2026, 12, 31, 16, tzinfo=UTC)  # 2027-01-01 01:00 in Tokyo

    assert [m.month for m in monthly([event(1, Verdict.LIKE, late_night)], {1}, T, TOKYO)] == [
        "2027-01"
    ]
    assert [m.month for m in monthly([event(1, Verdict.LIKE, late_night)], {1}, T, UTC)] == [
        "2026-12"
    ]


def test_first_rating_decides_month_and_verdict() -> None:
    events = [
        event(1, Verdict.LIKE, datetime(2026, 1, 10, tzinfo=UTC), score=5),
        event(1, Verdict.DISLIKE, datetime(2026, 3, 10, tzinfo=UTC), score=1),  # re-rated
        event(2, Verdict.UNRATED, datetime(2026, 2, 1, tzinfo=UTC)),  # not a rating
        event(2, Verdict.NEUTRAL, datetime(2026, 3, 2, tzinfo=UTC)),
        event(3, Verdict.LIKE, datetime(2026, 3, 3, tzinfo=UTC)),  # track deleted since
    ]

    months = monthly(events, {1, 2}, T, UTC)

    assert [m.month for m in months] == ["2026-01", "2026-02", "2026-03"]
    january, february, march = months
    assert (january.n_like, january.mean_score.mean, january.track_ids) == (1, 5.0, [1])
    assert february.like_rate.n == 0 and february.like_rate.rate is None
    assert (march.n_neutral, march.n_dislike, march.track_ids) == (1, 0, [2])


def test_year_boundary_is_filled() -> None:
    events = [
        event(1, Verdict.LIKE, datetime(2026, 11, 1, tzinfo=UTC)),
        event(2, Verdict.LIKE, datetime(2027, 2, 1, tzinfo=UTC)),
    ]

    assert [m.month for m in monthly(events, {1, 2}, T, UTC)] == [
        "2026-11",
        "2026-12",
        "2027-01",
        "2027-02",
    ]
