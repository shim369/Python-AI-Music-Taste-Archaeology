"""Structured analysis results.

These models are the single source of truth for the UI, for the snapshot stored in
`analysis_runs.stats_snapshot`, and (in Phase 5) for building the Gemini payload.
Track and artist names appear here for the UI only; the Gemini payload builder
selects a restricted subset.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from music_taste.config import AnalysisThresholds
from music_taste.database.models import Verdict
from music_taste.services.analysis.stats import Finding


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class RateEstimate(_Model):
    """A proportion with its sample size; `rate` and the interval are None when n == 0."""

    n: int
    k: int
    rate: float | None
    ci_low: float | None
    ci_high: float | None


class MeanEstimate(_Model):
    n: int
    mean: float | None


class Comparison(_Model):
    """Difference between group A and group B (A - B)."""

    n_a: int
    n_b: int
    diff: float | None
    ci_low: float | None
    ci_high: float | None
    finding: Finding
    needed_a: int
    needed_b: int


class DataQuality(_Model):
    n_tracks: int
    n_rated: int
    n_unrated: int
    n_scored: int
    n_with_comment: int
    n_tags_reviewed: int
    n_rated_and_tags_reviewed: int
    n_without_album: int
    n_tags: int
    notes: list[str]


class VerdictCount(_Model):
    verdict: Verdict
    count: int
    share_of_all: float | None
    share_of_rated: float | None


class Distribution(_Model):
    counts: list[VerdictCount]
    like_rate: RateEstimate
    score_histogram: dict[int, int]
    mean_score: MeanEstimate


class GroupTendency(_Model):
    key: str
    label: str
    n_rated: int
    n_like: int
    n_neutral: int
    n_dislike: int
    like_rate: RateEstimate
    mean_score: MeanEstimate
    sufficient: bool
    needed: int


class TagRelationship(_Model):
    tag_id: int
    tag_name: str
    with_tag: RateEstimate
    without_tag: RateEstimate
    like_rate_comparison: Comparison
    score_with: MeanEstimate
    score_without: MeanEstimate
    score_comparison: Comparison
    n_excluded_unreviewed: int


class TagPrevalence(_Model):
    """How often a tag appears among liked vs disliked tracks (tag-reviewed tracks only)."""

    tag_id: int
    tag_name: str
    in_liked: RateEstimate
    in_disliked: RateEstimate
    comparison: Comparison


class HighLowComparison(_Model):
    n_liked: int
    n_disliked: int
    n_liked_reviewed: int
    n_disliked_reviewed: int
    liked_score: MeanEstimate
    disliked_score: MeanEstimate
    tags: list[TagPrevalence]


class DriftWindow(_Model):
    index: int
    start: datetime
    end: datetime
    like_rate: RateEstimate


class Drift(_Model):
    window_size: int
    windows: list[DriftWindow]
    first_vs_last: Comparison | None
    n_tracks_rerated: int
    n_rating_changes: int


class MonthlyTaste(_Model):
    """First ratings given in one calendar month, judged by the verdict given at the time."""

    month: str  # "YYYY-MM" in the configured time zone
    n_like: int
    n_neutral: int
    n_dislike: int
    like_rate: RateEstimate
    mean_score: MeanEstimate
    # In the order they were first rated.
    track_ids: list[int]


class TasteReport(_Model):
    generated_at: datetime
    thresholds: AnalysisThresholds
    data_quality: DataQuality
    distribution: Distribution
    artists: list[GroupTendency]
    albums: list[GroupTendency]
    tags: list[TagRelationship]
    high_low: HighLowComparison
    drift: Drift
    # Every month from the first to the last first rating, empty months included.
    monthly: list[MonthlyTaste]
