"""The only data that may be sent to Gemini (design §2.4).

Spotify's Developer Policy (III.14) forbids ingesting Spotify Content into an AI model.
So the payload is an allowlist: counts and averages of the user's own ratings, and the
user's own tag names. There is no field for a title, artist, album, ID, date or comment.
A tag named after an artist in the library is left out as well.
"""

from __future__ import annotations

from collections.abc import Sequence
from itertools import combinations

from pydantic import BaseModel, ConfigDict

from music_taste.config import AnalysisThresholds
from music_taste.database.models import Verdict
from music_taste.services.library import TagSummary, TrackSummary
from music_taste.utils.normalize import normalize_text

MAX_TAGS = 40
MAX_PAIRS = 30
MIN_PAIR_TRACKS = 2


class _Allowed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class GroupStats(_Allowed):
    n: int
    like_rate: float | None
    mean_score: float | None


class TagStats(_Allowed):
    tag: str
    with_tag: GroupStats
    without_tag: GroupStats


class PairStats(_Allowed):
    tags: tuple[str, str]
    with_both: GroupStats


class GeminiPayload(_Allowed):
    """Covers rated tracks whose tags are marked as reviewed."""

    min_group_size: int
    all_tracks: GroupStats
    tags: list[TagStats]
    tag_pairs: list[PairStats]


class BuiltPayload(BaseModel):
    payload: GeminiPayload
    # Tags that exist but are not sent because they match an artist's name.
    withheld_tags: list[str]


def build_payload(
    tracks: Sequence[TrackSummary], tags: Sequence[TagSummary], t: AnalysisThresholds
) -> BuiltPayload:
    usable = [x for x in tracks if x.is_rated and x.tags_reviewed]
    artist_names = {normalize_text(name) for x in tracks for name in x.artists}
    withheld = [tag.name for tag in tags if normalize_text(tag.name) in artist_names]

    counted = [
        (tag, [x for x in usable if tag.id in x.tag_ids])
        for tag in tags
        if tag.name not in withheld
    ]
    sent = sorted((c for c in counted if c[1]), key=lambda c: (-len(c[1]), c[0].name))[:MAX_TAGS]

    pairs = []
    for (a, with_a), (b, _) in combinations(sent, 2):
        both = [x for x in with_a if b.id in x.tag_ids]
        if len(both) >= MIN_PAIR_TRACKS:
            pairs.append(PairStats(tags=(a.name, b.name), with_both=_stats(both)))
    pairs.sort(key=lambda p: (-p.with_both.n, p.tags))

    return BuiltPayload(
        payload=GeminiPayload(
            min_group_size=t.min_group_size,
            all_tracks=_stats(usable),
            tags=[
                TagStats(
                    tag=tag.name,
                    with_tag=_stats(having),
                    without_tag=_stats([x for x in usable if tag.id not in x.tag_ids]),
                )
                for tag, having in sent
            ],
            tag_pairs=pairs[:MAX_PAIRS],
        ),
        withheld_tags=withheld,
    )


def _stats(tracks: Sequence[TrackSummary]) -> GroupStats:
    n = len(tracks)
    scores = [x.score for x in tracks if x.score is not None]
    likes = sum(1 for x in tracks if x.verdict is Verdict.LIKE)
    return GroupStats(
        n=n,
        like_rate=round(likes / n, 2) if n else None,
        mean_score=round(sum(scores) / len(scores), 2) if scores else None,
    )
