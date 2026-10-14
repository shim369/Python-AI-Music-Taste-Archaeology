from __future__ import annotations

from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.models import Verdict
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.analysis import AnalysisService, Finding
from music_taste.services.library import LibraryService


def test_end_to_end_from_manual_entry_to_report(session: Session) -> None:
    library = LibraryService(session)
    tag = library.create_tag(TagInput(name="ギターの質感"))
    for i in range(6):
        t = library.add_manual_track(ManualTrackInput(title=f"Loud {i}", artists=["A"], album="X"))
        library.submit_queue_item(t.track.id, RatingInput(verdict=Verdict.LIKE, score=5), [tag.id])
    for i in range(6):
        t = library.add_manual_track(ManualTrackInput(title=f"Soft {i}", artists=["B"]))
        library.submit_queue_item(t.track.id, RatingInput(verdict=Verdict.DISLIKE, score=1), [])
    library.add_manual_track(ManualTrackInput(title="Unrated", artists=["C"]))

    report = AnalysisService(session, AnalysisThresholds(bootstrap_samples=300)).build_report()

    assert report.data_quality.n_tracks == 13
    assert report.data_quality.n_rated == 12
    assert report.distribution.like_rate.rate == 0.5
    assert {a.label for a in report.artists} == {"A", "B"}
    assert [a.label for a in report.albums] == ["X"]
    assert report.tags[0].like_rate_comparison.finding is Finding.HIGHER
    assert len(report.drift.windows) == 2  # 12 first ratings, window size 10
