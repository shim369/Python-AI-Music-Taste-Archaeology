"""Picks unrated library tracks from the hypotheses. No AI is involved here.

An unrated track matches a hypothesis in one of two ways:
- it already carries the tags, or
- its tags are not reviewed yet, but at least half of the artist's reviewed tracks
  (two or more) carry them.
Tracks that match neither are not picked: nothing is known about them, and the app says
so instead of guessing.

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
MIN_ARTIST_TRACKS = 2
MIN_ARTIST_SHARE = 0.5


class Basis(enum.StrEnum):
    SUPPORTED = "supported"
    TESTING = "testing"


class Match(enum.StrEnum):
    TAG = "tag"
    ARTIST = "artist"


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
    match: Match
    reason: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class _Evidence:
    match: Match
    share: float
    text: str


def pick_tracks(
    tracks: Sequence[TrackSummary],
    rules: Sequence[JudgedRule],
    *,
    limit: int = MAX_PICKS,
    skip: Collection[int] = (),
) -> list[Pick]:
    """`skip` holds IDs of tracks that must not be picked; they still count as evidence."""
    reviewed_by_artist: dict[int, list[TrackSummary]] = {}
    for track in tracks:
        if track.tags_reviewed and track.artist_ids:
            reviewed_by_artist.setdefault(track.artist_ids[0], []).append(track)

    ranked: list[tuple[tuple[float, ...], Pick]] = []
    for track in tracks:
        if track.is_rated or track.id in skip:
            continue
        best: tuple[tuple[float, ...], Pick] | None = None
        avoid = False
        for item in rules:
            comparison = item.judgement.comparison
            if comparison is None or comparison.diff is None:
                continue
            evidence = _evidence(item, track, reviewed_by_artist)
            if evidence is None:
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
                float(evidence.match is Match.TAG),
                comparison.diff / scale * evidence.share,
            )
            if best is None or rank > best[0]:
                best = (
                    rank,
                    Pick(
                        track=track,
                        hypothesis=item.title,
                        basis=basis,
                        match=evidence.match,
                        reason=evidence.text,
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


def _evidence(
    item: JudgedRule, track: TrackSummary, reviewed_by_artist: dict[int, list[TrackSummary]]
) -> _Evidence | None:
    tags = " ".join(f"#{name}" for name in item.tag_names)
    if item.rule.applies_to(track):
        return _Evidence(Match.TAG, 1.0, f"この曲に {tags} が付いています")
    # A reviewed track without the tag is known not to have it.
    if track.tags_reviewed or not track.artist_ids:
        return None
    known = reviewed_by_artist.get(track.artist_ids[0], [])
    k = sum(1 for x in known if item.rule.applies_to(x))
    if len(known) < MIN_ARTIST_TRACKS or k / len(known) < MIN_ARTIST_SHARE:
        return None
    return _Evidence(
        Match.ARTIST,
        k / len(known),
        f"{track.primary_artist} のタグ付け済み{len(known)}曲のうち{k}曲に {tags} が付いています",
    )
