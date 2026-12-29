from __future__ import annotations

import pytest

from music_taste.database.models import CheckVerdict, Verdict
from music_taste.services.hypothesis.prompt import clean_genres
from music_taste.services.hypothesis.rules import Direction, Metric, Rule, judge
from music_taste.services.library import TrackSummary
from tests.factories import GUITAR, MELANCHOLY, T, track

IDS = {GUITAR.id, MELANCHOLY.id}


def library(
    liked_with: int, disliked_with: int, liked_without: int, disliked_without: int
) -> list[TrackSummary]:
    groups = [
        (liked_with, Verdict.LIKE, (GUITAR,)),
        (disliked_with, Verdict.DISLIKE, (GUITAR,)),
        (liked_without, Verdict.LIKE, ()),
        (disliked_without, Verdict.DISLIKE, ()),
    ]
    rows = [(verdict, tags) for n, verdict, tags in groups for _ in range(n)]
    return [
        track(i, v, score=5 if v is Verdict.LIKE else 1, tags=tags)
        for i, (v, tags) in enumerate(rows, start=1)
    ]


def rule(direction: Direction = Direction.HIGHER, metric: Metric = Metric.LIKE_RATE) -> Rule:
    return Rule(tag_ids=(GUITAR.id,), metric=metric, direction=direction)


@pytest.mark.parametrize("metric", list(Metric))
def test_a_clear_difference_supports_one_direction_only(metric: Metric) -> None:
    tracks = library(8, 0, 0, 8)
    up = judge(rule(metric=metric), tracks, IDS, T)
    assert up.verdict is CheckVerdict.SUPPORTED
    assert up.value_with is not None and up.value_without is not None
    assert up.value_with > up.value_without
    assert judge(rule(Direction.LOWER, metric), tracks, IDS, T).verdict is (
        CheckVerdict.NOT_SUPPORTED
    )


def test_four_tracks_are_too_few_and_five_are_enough() -> None:
    assert judge(rule(), library(4, 0, 0, 8), IDS, T).verdict is CheckVerdict.INCONCLUSIVE
    assert judge(rule(), library(5, 0, 0, 8), IDS, T).verdict is CheckVerdict.SUPPORTED


def test_an_interval_across_zero_stays_open() -> None:
    assert judge(rule(), library(3, 3, 3, 4), IDS, T).verdict is CheckVerdict.INCONCLUSIVE


def test_no_practical_difference_is_not_support() -> None:
    assert judge(rule(), library(8, 0, 8, 0), IDS, T).verdict is CheckVerdict.NOT_SUPPORTED


def test_a_pair_needs_both_tags() -> None:
    both = Rule(
        tag_ids=(GUITAR.id, MELANCHOLY.id), metric=Metric.LIKE_RATE, direction=Direction.HIGHER
    )
    assert both.applies_to(track(1, tags=(GUITAR, MELANCHOLY)))
    assert not both.applies_to(track(2, tags=(GUITAR,)))


def test_a_deleted_tag_cannot_be_checked() -> None:
    judgement = judge(rule(), library(8, 0, 0, 8), {MELANCHOLY.id}, T)
    assert judgement.verdict is CheckVerdict.NOT_EVALUABLE
    assert judgement.comparison is None


def test_unreviewed_and_unrated_tracks_do_not_count() -> None:
    tracks = [track(1, tags=(GUITAR,)), track(2, Verdict.LIKE, tags=(GUITAR,), reviewed=False)]
    comparison = judge(rule(), tracks, IDS, T).comparison
    assert comparison is not None
    assert (comparison.n_a, comparison.n_b) == (0, 0)


def test_genres_are_plain_words() -> None:
    assert clean_genres(
        ["Shoegaze", "shoegaze ", 'x" artist:"y', "シティポップ", "r&b", "a", "j-pop"]
    ) == (
        "shoegaze",
        "r&b",
        "j-pop",
    )
