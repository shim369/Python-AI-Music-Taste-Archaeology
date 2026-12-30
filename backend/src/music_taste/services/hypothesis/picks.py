"""Picks unrated library tracks from the hypotheses. No AI is involved here.

An unrated track matches a hypothesis when the user has already given it the tags. Other
tracks are not picked: nothing is known about them, and the app says so instead of
guessing. Guessing from the artist's other tracks is left out on purpose, because Spotify's
Developer Policy (III.13) forbids analyzing Spotify Content.

Hypotheses that hold come first. Undecided ones that point upwards are used after that,
marked as "testing", because rating those tracks is what settles them. Tracks that match
a combination the user tends to dislike are left out.
"""

from __future__ import annotations

import enum
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from music_taste.services.analysis.stats import Finding
from music_taste.services.hypothesis.rules import Judgement, Metric, Rule
from music_taste.services.library import TrackSummary

MAX_PICKS = 10
MAX_PER_ARTIST = 2


class Basis(enum.StrEnum):
    SUPPORTED = "supported"
    TESTING = "testing"


@dataclass(frozen=True)
class JudgedRule:
    title: str
    rule: Rule
    tag_names: tuple[str, ...]
    judgement: Judgement


class Pick(BaseModel):
    model_config = ConfigDict(frozen=True)

    track: TrackSummary
    hypothesis: str
    basis: Basis
    tags: tuple[str, ...]


def pick_tracks(
    tracks: Sequence[TrackSummary],
    rules: Sequence[JudgedRule],
    *,
    limit: int = MAX_PICKS,
    skip: Collection[int] = (),
) -> list[Pick]:
    """`skip` holds IDs of tracks that must not be picked."""
    ranked: list[tuple[tuple[float, ...], Pick]] = []
    for track in tracks:
        if track.is_rated or track.id in skip:
            continue
        best: tuple[tuple[float, ...], Pick] | None = None
        avoid = False
        for item in rules:
            comparison = item.judgement.comparison
            if comparison is None or comparison.diff is None or not item.rule.applies_to(track):
                continue
            if comparison.finding is Finding.LOWER:
                avoid = True
                break
            if comparison.finding is Finding.HIGHER:
                basis = Basis.SUPPORTED
            elif comparison.finding is not Finding.NO_PRACTICAL_DIFFERENCE and comparison.diff > 0:
                basis = Basis.TESTING
            else:
                continue
            # Score differences span 4 points, like rates 1: put them on one scale.
            scale = 4.0 if item.rule.metric is Metric.MEAN_SCORE else 1.0
            rank = (
                float(basis is Basis.SUPPORTED),
                comparison.diff / scale,
            )
            if best is None or rank > best[0]:
                best = (
                    rank,
                    Pick(
                        track=track,
                        hypothesis=item.title,
                        basis=basis,
                        tags=item.tag_names,
                    ),
                )
        if best is not None and not avoid:
            ranked.append(best)

    ranked.sort(key=lambda r: r[0], reverse=True)  # stable: older tracks first on a tie
    picks: list[Pick] = []
    per_artist: Counter[str] = Counter()
    for _, pick in ranked:
        artist = pick.track.primary_artist
        if per_artist[artist] >= MAX_PER_ARTIST:
            continue
        per_artist[artist] += 1
        picks.append(pick)
        if len(picks) == limit:
            break
    return picks
