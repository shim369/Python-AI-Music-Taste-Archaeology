"""Builders for analysis inputs shared by unit tests."""

from __future__ import annotations

from datetime import UTC, datetime

from music_taste.config import AnalysisThresholds
from music_taste.database.models import MetadataSource, Verdict
from music_taste.services.library import TagSummary, TrackSummary

T = AnalysisThresholds(bootstrap_samples=500, drift_window_size=3)
BASE = datetime(2026, 1, 1, tzinfo=UTC)
NOW = datetime(2026, 10, 14, tzinfo=UTC)

GUITAR = TagSummary(id=1, name="ギターの質感", description=None, track_count=0)
MELANCHOLY = TagSummary(id=2, name="哀愁", description=None, track_count=0)


def track(
    track_id: int,
    verdict: Verdict = Verdict.UNRATED,
    *,
    score: int | None = None,
    artists: tuple[tuple[int, str], ...] = ((1, "Artist"),),
    album: tuple[int, str] | None = None,
    tags: tuple[TagSummary, ...] = (),
    reviewed: bool = True,
    comment: str | None = None,
) -> TrackSummary:
    return TrackSummary(
        id=track_id,
        pseudonym=f"T{track_id:04d}",
        title=f"Song {track_id}",
        artists=tuple(name for _, name in artists),
        artist_ids=tuple(aid for aid, _ in artists),
        album=album[1] if album else None,
        album_id=album[0] if album else None,
        image_url=None,
        spotify_url=None,
        metadata_source=MetadataSource.MANUAL,
        origins=(),
        verdict=verdict,
        score=score,
        comment=comment,
        rated_at=BASE if verdict is not Verdict.UNRATED else None,
        tags=tuple(t.name for t in tags),
        tag_ids=tuple(t.id for t in tags),
        tags_reviewed=reviewed,
        created_at=BASE,
    )
