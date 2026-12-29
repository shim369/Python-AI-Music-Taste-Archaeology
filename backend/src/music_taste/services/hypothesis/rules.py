"""Hypotheses as rules that the app checks by calculation (design §7.2, §7.3).

Gemini only words a hypothesis and names the tags; whether it holds is decided here from
the user's own ratings, with the same comparison the analysis page uses.
"""

from __future__ import annotations

import enum
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field

from music_taste.config import AnalysisThresholds
from music_taste.database.models import CheckVerdict, Verdict
from music_taste.services.analysis.analyzer import compare
from music_taste.services.analysis.report import Comparison
from music_taste.services.analysis.stats import Finding
from music_taste.services.library import TrackSummary


class Metric(enum.StrEnum):
    LIKE_RATE = "like_rate"
    MEAN_SCORE = "mean_score"


class Direction(enum.StrEnum):
    HIGHER = "higher"
    LOWER = "lower"


class Rule(BaseModel):
    """Tracks that carry all of `tag_ids` score higher / lower than the other tracks."""

    model_config = ConfigDict(frozen=True)

    # IDs, so that renaming a tag does not break the rule.
    tag_ids: tuple[int, ...] = Field(min_length=1, max_length=2)
    metric: Metric
    direction: Direction
    # Spotify genre words to look for new music with: Gemini's guess from the tag names.
    genres: tuple[str, ...] = ()

    @property
    def key(self) -> tuple[frozenset[int], Metric, Direction]:
        """Two rules with the same key claim the same thing."""
        return frozenset(self.tag_ids), self.metric, self.direction

    def applies_to(self, track: TrackSummary) -> bool:
        return set(self.tag_ids).issubset(track.tag_ids)


class Judgement(BaseModel):
    model_config = ConfigDict(frozen=True)

    verdict: CheckVerdict
    # Tagged tracks minus the others; None when a tag of the rule no longer exists.
    comparison: Comparison | None
    # The metric for tagged tracks and for the others: a rate (0-1) or a score (1-5).
    value_with: float | None = None
    value_without: float | None = None


def judge(
    rule: Rule,
    tracks: Sequence[TrackSummary],
    existing_tag_ids: set[int],
    t: AnalysisThresholds,
) -> Judgement:
    if not existing_tag_ids.issuperset(rule.tag_ids):
        return Judgement(verdict=CheckVerdict.NOT_EVALUABLE, comparison=None)
    having: list[float] = []
    others: list[float] = []
    for track in tracks:
        if not (track.is_rated and track.tags_reviewed):
            continue
        if rule.metric is Metric.LIKE_RATE:
            value = float(track.verdict is Verdict.LIKE)
        elif track.score is not None:
            value = float(track.score)
        else:
            continue
        (having if rule.applies_to(track) else others).append(value)
    comparison = compare(having, others, t)
    return Judgement(
        verdict=_verdict(rule.direction, comparison.finding),
        comparison=comparison,
        value_with=sum(having) / len(having) if having else None,
        value_without=sum(others) / len(others) if others else None,
    )


def _verdict(direction: Direction, finding: Finding) -> CheckVerdict:
    if finding in (Finding.INSUFFICIENT_DATA, Finding.UNCLEAR):
        return CheckVerdict.INCONCLUSIVE
    if finding.value == direction.value:
        return CheckVerdict.SUPPORTED
    return CheckVerdict.NOT_SUPPORTED  # the opposite, or no practical difference
