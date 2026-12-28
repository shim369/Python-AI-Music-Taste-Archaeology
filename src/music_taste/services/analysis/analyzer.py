"""Turns the library into a `TasteReport`.

`analyze` is a pure function over plain inputs so it can be tested without a database.
`AnalysisService` loads those inputs from the session.

Rules that keep conclusions honest:
- Only rated tracks (like / neutral / dislike) enter rate calculations; unrated ones are counted.
- Mean scores use only tracks that have a 1-5 score.
- Tag comparisons use only tracks whose tags were marked as reviewed. An unreviewed
  track without a tag is "unknown", not "does not have this feature".
- Group results below `min_group_size` are reported as insufficient, with the number
  of additional ratings needed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.base import utc_now
from music_taste.database.models import Verdict
from music_taste.repositories.library import RatingEventRepository
from music_taste.services.analysis.report import (
    Comparison,
    DataQuality,
    Distribution,
    Drift,
    DriftWindow,
    GroupTendency,
    HighLowComparison,
    MeanEstimate,
    MonthlyTaste,
    RateEstimate,
    TagPrevalence,
    TagRelationship,
    TasteReport,
    VerdictCount,
)
from music_taste.services.analysis.stats import (
    Finding,
    additional_needed,
    bootstrap_mean_difference,
    classify_difference,
    wilson_interval,
)
from music_taste.services.library import LibraryService, TagSummary, TrackSummary

RATED_VERDICTS = (Verdict.LIKE, Verdict.NEUTRAL, Verdict.DISLIKE)


@dataclass(frozen=True)
class RatingEventRow:
    track_id: int
    verdict: Verdict
    score: int | None
    occurred_at: datetime


# --- Estimation helpers ----------------------------------------------------


def rate_estimate(k: int, n: int, t: AnalysisThresholds) -> RateEstimate:
    if n == 0:
        return RateEstimate(n=0, k=0, rate=None, ci_low=None, ci_high=None)
    low, high = wilson_interval(k, n, t.confidence_level)
    return RateEstimate(n=n, k=k, rate=k / n, ci_low=low, ci_high=high)


def mean_estimate(values: pd.Series) -> MeanEstimate:
    clean = values.dropna()
    return MeanEstimate(n=int(clean.size), mean=float(clean.mean()) if clean.size else None)


def compare(a: Sequence[float], b: Sequence[float], t: AnalysisThresholds) -> Comparison:
    n_a, n_b = len(a), len(b)
    needed_a, needed_b = additional_needed(n_a, t), additional_needed(n_b, t)
    if n_a == 0 or n_b == 0:
        return Comparison(
            n_a=n_a,
            n_b=n_b,
            diff=None,
            ci_low=None,
            ci_high=None,
            finding=Finding.INSUFFICIENT_DATA,
            needed_a=needed_a,
            needed_b=needed_b,
        )
    diff, low, high = bootstrap_mean_difference(
        a,
        b,
        confidence_level=t.confidence_level,
        samples=t.bootstrap_samples,
        seed=t.random_seed,
    )
    return Comparison(
        n_a=n_a,
        n_b=n_b,
        diff=diff,
        ci_low=low,
        ci_high=high,
        finding=classify_difference(n_a, n_b, low, high, t),
        needed_a=needed_a,
        needed_b=needed_b,
    )


# --- Frame ----------------------------------------------------------------


def build_frame(tracks: Sequence[TrackSummary]) -> pd.DataFrame:
    rows = [
        {
            "track_id": t.id,
            "title": t.title,
            "artist_ids": list(t.artist_ids),
            "artists": list(t.artists),
            "album_id": t.album_id,
            "album": t.album,
            "verdict": t.verdict.value,
            "score": float(t.score) if t.score is not None else np.nan,
            "has_comment": t.comment is not None,
            "tags_reviewed": t.tags_reviewed,
            "tag_ids": set(t.tag_ids),
        }
        for t in tracks
    ]
    columns = [
        "track_id",
        "title",
        "artist_ids",
        "artists",
        "album_id",
        "album",
        "verdict",
        "score",
        "has_comment",
        "tags_reviewed",
        "tag_ids",
    ]
    frame = pd.DataFrame(rows, columns=columns)
    # Explicit dtypes: on an empty frame these columns would be `object`, and boolean
    # indexing with an object Series is treated as column selection.
    frame["score"] = frame["score"].astype(float)
    frame["has_comment"] = frame["has_comment"].astype(bool)
    frame["tags_reviewed"] = frame["tags_reviewed"].astype(bool)
    frame["rated"] = frame["verdict"].isin([v.value for v in RATED_VERDICTS]).astype(bool)
    frame["like"] = (frame["verdict"] == Verdict.LIKE.value).astype(int)
    return frame


# --- Sections -------------------------------------------------------------


def data_quality(frame: pd.DataFrame, n_tags: int, t: AnalysisThresholds) -> DataQuality:
    rated = frame[frame["rated"]]
    n_rated = len(rated)
    n_scored = int(rated["score"].notna().sum())
    n_reviewed_rated = int(rated["tags_reviewed"].sum())
    n_without_album = int(frame["album_id"].isna().sum())

    notes: list[str] = []
    if len(frame) == 0:
        notes.append("楽曲がまだ登録されていません。")
    elif n_rated == 0:
        notes.append("評価済みの曲がまだありません。")
    if 0 < n_rated < t.min_group_size * 2:
        notes.append(
            f"評価済みは{n_rated}件です。比較には各グループに{t.min_group_size}件以上必要なため、"
            "ほとんどの結果は参考値です。"
        )
    if n_rated and n_scored < n_rated:
        notes.append(
            f"評価済み{n_rated}件のうち、5段階評価があるのは{n_scored}件です。"
            "平均点はこの件数から計算しています。"
        )
    if n_rated and n_reviewed_rated < n_rated:
        notes.append(
            f"評価済みのうち{n_rated - n_reviewed_rated}件はタグ付けが未完了のため、"
            "タグの分析から除外しています。"
        )
    if n_without_album:
        notes.append(
            f"アルバム情報のない曲が{n_without_album}件あり、アルバム別の分析から除外しています。"
        )

    return DataQuality(
        n_tracks=len(frame),
        n_rated=n_rated,
        n_unrated=len(frame) - n_rated,
        n_scored=n_scored,
        n_with_comment=int(frame["has_comment"].sum()),
        n_tags_reviewed=int(frame["tags_reviewed"].sum()),
        n_rated_and_tags_reviewed=n_reviewed_rated,
        n_without_album=n_without_album,
        n_tags=n_tags,
        notes=notes,
    )


def distribution(frame: pd.DataFrame, t: AnalysisThresholds) -> Distribution:
    total = len(frame)
    rated = frame[frame["rated"]]
    n_rated = len(rated)
    counts = []
    for verdict in (*RATED_VERDICTS, Verdict.UNRATED):
        count = int((frame["verdict"] == verdict.value).sum())
        counts.append(
            VerdictCount(
                verdict=verdict,
                count=count,
                share_of_all=count / total if total else None,
                share_of_rated=(
                    count / n_rated if n_rated and verdict is not Verdict.UNRATED else None
                ),
            )
        )
    scores = rated["score"].dropna().astype(int)
    histogram = {s: int((scores == s).sum()) for s in range(1, 6)}
    return Distribution(
        counts=counts,
        like_rate=rate_estimate(int(rated["like"].sum()), n_rated, t),
        score_histogram=histogram,
        mean_score=mean_estimate(rated["score"]),
    )


def _group_tendencies(
    rated: pd.DataFrame, key_col: str, label_of: Callable[[int], str], t: AnalysisThresholds
) -> list[GroupTendency]:
    results = []
    for _, group in rated.groupby(key_col, sort=False):
        key = int(group[key_col].iloc[0])
        n = len(group)
        verdicts = group["verdict"]
        results.append(
            GroupTendency(
                key=str(key),
                label=label_of(key),
                n_rated=n,
                n_like=int((verdicts == Verdict.LIKE.value).sum()),
                n_neutral=int((verdicts == Verdict.NEUTRAL.value).sum()),
                n_dislike=int((verdicts == Verdict.DISLIKE.value).sum()),
                like_rate=rate_estimate(int(group["like"].sum()), n, t),
                mean_score=mean_estimate(group["score"]),
                sufficient=n >= t.min_group_size,
                needed=additional_needed(n, t),
            )
        )
    return sorted(results, key=lambda g: (-g.n_rated, g.label))


def artist_tendencies(frame: pd.DataFrame, t: AnalysisThresholds) -> list[GroupTendency]:
    """Every credited artist counts, so a featured artist also gets the track."""
    rated = frame[frame["rated"]]
    if rated.empty:
        return []
    pairs = rated.explode(["artist_ids", "artists"]).dropna(subset=["artist_ids"])
    names = dict(zip(pairs["artist_ids"].astype(int), pairs["artists"], strict=True))
    pairs = pairs.assign(artist_id=pairs["artist_ids"].astype(int))
    return _group_tendencies(pairs, "artist_id", lambda k: str(names[k]), t)


def album_tendencies(frame: pd.DataFrame, t: AnalysisThresholds) -> list[GroupTendency]:
    rated = frame[frame["rated"] & frame["album_id"].notna()]
    if rated.empty:
        return []
    rated = rated.assign(album_key=rated["album_id"].astype(int))
    titles = dict(zip(rated["album_key"], rated["album"], strict=True))
    return _group_tendencies(rated, "album_key", lambda k: str(titles[k]), t)


def tag_relationships(
    frame: pd.DataFrame, tags: Sequence[TagSummary], t: AnalysisThresholds
) -> list[TagRelationship]:
    rated = frame[frame["rated"]]
    reviewed = rated[rated["tags_reviewed"]]
    unreviewed = rated[~rated["tags_reviewed"]]
    results = []
    for tag in tags:
        has_tag = reviewed["tag_ids"].apply(lambda ids, tid=tag.id: tid in ids).astype(bool)
        with_tag, without_tag = reviewed[has_tag], reviewed[~has_tag]
        unreviewed_with_tag = unreviewed["tag_ids"].apply(lambda ids, tid=tag.id: tid in ids)
        results.append(
            TagRelationship(
                tag_id=tag.id,
                tag_name=tag.name,
                with_tag=rate_estimate(int(with_tag["like"].sum()), len(with_tag), t),
                without_tag=rate_estimate(int(without_tag["like"].sum()), len(without_tag), t),
                like_rate_comparison=compare(
                    with_tag["like"].tolist(), without_tag["like"].tolist(), t
                ),
                score_with=mean_estimate(with_tag["score"]),
                score_without=mean_estimate(without_tag["score"]),
                score_comparison=compare(
                    with_tag["score"].dropna().tolist(), without_tag["score"].dropna().tolist(), t
                ),
                n_excluded_unreviewed=int(unreviewed_with_tag.sum()),
            )
        )
    return sorted(results, key=lambda r: (-r.with_tag.n, r.tag_name))


def high_low(
    frame: pd.DataFrame, tags: Sequence[TagSummary], t: AnalysisThresholds
) -> HighLowComparison:
    liked = frame[frame["verdict"] == Verdict.LIKE.value]
    disliked = frame[frame["verdict"] == Verdict.DISLIKE.value]
    liked_r = liked[liked["tags_reviewed"]]
    disliked_r = disliked[disliked["tags_reviewed"]]

    prevalences = []
    for tag in tags:
        in_liked = liked_r["tag_ids"].apply(lambda ids, tid=tag.id: int(tid in ids)).tolist()
        in_disliked = disliked_r["tag_ids"].apply(lambda ids, tid=tag.id: int(tid in ids)).tolist()
        prevalences.append(
            TagPrevalence(
                tag_id=tag.id,
                tag_name=tag.name,
                in_liked=rate_estimate(sum(in_liked), len(in_liked), t),
                in_disliked=rate_estimate(sum(in_disliked), len(in_disliked), t),
                comparison=compare(in_liked, in_disliked, t),
            )
        )
    prevalences.sort(key=lambda p: (-(abs(p.comparison.diff or 0.0)), p.tag_name))
    return HighLowComparison(
        n_liked=len(liked),
        n_disliked=len(disliked),
        n_liked_reviewed=len(liked_r),
        n_disliked_reviewed=len(disliked_r),
        liked_score=mean_estimate(liked["score"]),
        disliked_score=mean_estimate(disliked["score"]),
        tags=prevalences,
    )


def first_ratings(
    events: Sequence[RatingEventRow], existing_track_ids: set[int]
) -> tuple[list[RatingEventRow], dict[int, int]]:
    """Each existing track's first non-unrated event, oldest first, and rated-event counts."""
    first: dict[int, RatingEventRow] = {}
    rated_events_per_track: dict[int, int] = {}
    for event in sorted(events, key=lambda e: e.occurred_at):
        if event.track_id not in existing_track_ids or event.verdict is Verdict.UNRATED:
            continue
        rated_events_per_track[event.track_id] = rated_events_per_track.get(event.track_id, 0) + 1
        first.setdefault(event.track_id, event)
    return sorted(first.values(), key=lambda e: e.occurred_at), rated_events_per_track


def monthly(
    events: Sequence[RatingEventRow],
    existing_track_ids: set[int],
    t: AnalysisThresholds,
    zone: tzinfo,
) -> list[MonthlyTaste]:
    """Like-rate of first ratings per calendar month, with the months in between filled in.

    Like `drift`, a later re-rating does not move a track to another month or change the
    verdict counted for it.
    """
    ordered, _ = first_ratings(events, existing_track_ids)
    if not ordered:
        return []
    by_month: dict[tuple[int, int], list[RatingEventRow]] = {}
    for event in ordered:
        local = event.occurred_at.astimezone(zone)
        by_month.setdefault((local.year, local.month), []).append(event)

    months = []
    year, month = min(by_month)
    last = max(by_month)
    while (year, month) <= last:
        chunk = by_month.get((year, month), [])
        counts = {v: sum(1 for e in chunk if e.verdict is v) for v in RATED_VERDICTS}
        scores = pd.Series([e.score for e in chunk if e.score is not None], dtype=float)
        months.append(
            MonthlyTaste(
                month=f"{year:04d}-{month:02d}",
                n_like=counts[Verdict.LIKE],
                n_neutral=counts[Verdict.NEUTRAL],
                n_dislike=counts[Verdict.DISLIKE],
                like_rate=rate_estimate(counts[Verdict.LIKE], len(chunk), t),
                mean_score=mean_estimate(scores),
                track_ids=[e.track_id for e in chunk],
            )
        )
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def drift(
    events: Sequence[RatingEventRow], existing_track_ids: set[int], t: AnalysisThresholds
) -> Drift:
    """Like-rate of *first* ratings in chronological windows.

    The verdict given at the time is used (not today's), so re-rating a song later does not
    rewrite the past. Re-ratings are counted separately.
    """
    ordered, rated_events_per_track = first_ratings(events, existing_track_ids)
    size = t.drift_window_size
    windows = []
    for index, start in enumerate(range(0, len(ordered), size)):
        chunk = ordered[start : start + size]
        likes = sum(1 for e in chunk if e.verdict is Verdict.LIKE)
        windows.append(
            DriftWindow(
                index=index,
                start=chunk[0].occurred_at,
                end=chunk[-1].occurred_at,
                like_rate=rate_estimate(likes, len(chunk), t),
            )
        )

    first_vs_last = None
    if len(windows) >= 2:
        first_chunk = [int(e.verdict is Verdict.LIKE) for e in ordered[:size]]
        last_start = (len(windows) - 1) * size
        last_chunk = [int(e.verdict is Verdict.LIKE) for e in ordered[last_start:]]
        first_vs_last = compare(last_chunk, first_chunk, t)

    return Drift(
        window_size=size,
        windows=windows,
        first_vs_last=first_vs_last,
        n_tracks_rerated=sum(1 for c in rated_events_per_track.values() if c > 1),
        n_rating_changes=sum(c - 1 for c in rated_events_per_track.values()),
    )


def analyze(
    tracks: Sequence[TrackSummary],
    tags: Sequence[TagSummary],
    events: Sequence[RatingEventRow],
    thresholds: AnalysisThresholds,
    *,
    now: datetime | None = None,
    zone: tzinfo = UTC,
) -> TasteReport:
    frame = build_frame(tracks)
    track_ids = {t.id for t in tracks}
    return TasteReport(
        generated_at=now or utc_now(),
        thresholds=thresholds,
        data_quality=data_quality(frame, len(tags), thresholds),
        distribution=distribution(frame, thresholds),
        artists=artist_tendencies(frame, thresholds),
        albums=album_tendencies(frame, thresholds),
        tags=tag_relationships(frame, tags, thresholds),
        high_low=high_low(frame, tags, thresholds),
        drift=drift(events, track_ids, thresholds),
        monthly=monthly(events, track_ids, thresholds, zone),
    )


class AnalysisService:
    def __init__(
        self, session: Session, thresholds: AnalysisThresholds, zone: tzinfo = UTC
    ) -> None:
        self._library = LibraryService(session)
        self._events = RatingEventRepository(session)
        self._thresholds = thresholds
        self._zone = zone

    def first_verdicts(self) -> dict[int, Verdict]:
        """The verdict each track got when it was first rated (what the monthly view counts)."""
        tracks = {t.id for t in self._library.list_tracks()}
        ordered, _ = first_ratings(self._event_rows(), tracks)
        return {e.track_id: e.verdict for e in ordered}

    def _event_rows(self) -> list[RatingEventRow]:
        return [
            RatingEventRow(
                track_id=e.track_id, verdict=e.verdict, score=e.score, occurred_at=e.occurred_at
            )
            for e in self._events.list_all()
        ]

    def build_report(self) -> TasteReport:
        events = self._event_rows()
        return analyze(
            self._library.list_tracks(),
            self._library.list_tags(),
            events,
            self._thresholds,
            zone=self._zone,
        )
