from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from music_taste.config import AnalysisThresholds
from music_taste.database.models import MetadataSource, Verdict
from music_taste.services.analysis import Finding, RatingEventRow, analyze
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


def test_empty_library_does_not_crash() -> None:
    report = analyze([], [GUITAR], [], T, now=NOW)

    assert report.data_quality.n_tracks == 0
    assert "楽曲がまだ登録されていません。" in report.data_quality.notes
    assert report.distribution.like_rate.rate is None
    assert report.distribution.mean_score.mean is None
    assert report.artists == [] and report.albums == []
    assert report.tags[0].like_rate_comparison.finding is Finding.INSUFFICIENT_DATA
    assert report.tags[0].like_rate_comparison.needed_a == T.min_group_size
    assert report.drift.windows == [] and report.drift.first_vs_last is None


def test_distribution_counts_and_shares() -> None:
    tracks = [
        track(1, Verdict.LIKE, score=5),
        track(2, Verdict.LIKE),
        track(3, Verdict.NEUTRAL, score=3),
        track(4, Verdict.DISLIKE, score=1),
        track(5),
    ]

    dist = analyze(tracks, [], [], T, now=NOW).distribution

    counts = {c.verdict: c for c in dist.counts}
    assert counts[Verdict.LIKE].count == 2
    assert counts[Verdict.LIKE].share_of_rated == pytest.approx(0.5)
    assert counts[Verdict.LIKE].share_of_all == pytest.approx(0.4)
    assert counts[Verdict.UNRATED].share_of_rated is None
    assert dist.like_rate.n == 4 and dist.like_rate.k == 2
    assert dist.mean_score.n == 3 and dist.mean_score.mean == pytest.approx(3.0)
    assert dist.score_histogram == {1: 1, 2: 0, 3: 1, 4: 0, 5: 1}


def test_data_quality_explains_missing_data() -> None:
    tracks = [
        track(1, Verdict.LIKE, score=4, reviewed=False, comment="c"),
        track(2, Verdict.DISLIKE, album=(1, "LP")),
        track(3),
    ]

    dq = analyze(tracks, [GUITAR], [], T, now=NOW).data_quality

    assert (dq.n_tracks, dq.n_rated, dq.n_unrated, dq.n_scored) == (3, 2, 1, 1)
    assert dq.n_with_comment == 1
    assert dq.n_rated_and_tags_reviewed == 1
    assert dq.n_without_album == 2
    joined = " ".join(dq.notes)
    assert "参考値" in joined
    assert "5段階評価があるのは1件" in joined
    assert "1件はタグ付けが未完了" in joined
    assert "アルバム情報のない曲が2件" in joined


def test_artist_tendency_counts_featured_artists_and_flags_small_groups() -> None:
    main, guest = (1, "Main"), (2, "Guest")
    tracks = [track(i, Verdict.LIKE, artists=(main,)) for i in range(1, 6)]
    tracks.append(track(6, Verdict.DISLIKE, artists=(main, guest)))
    tracks.append(track(7, artists=(guest,)))  # unrated: ignored

    artists = {a.label: a for a in analyze(tracks, [], [], T, now=NOW).artists}

    assert artists["Main"].n_rated == 6 and artists["Main"].n_like == 5
    assert artists["Main"].sufficient is True and artists["Main"].needed == 0
    assert artists["Guest"].n_rated == 1 and artists["Guest"].n_dislike == 1
    assert artists["Guest"].sufficient is False and artists["Guest"].needed == 4


def test_artists_with_same_name_are_kept_apart() -> None:
    tracks = [
        track(1, Verdict.LIKE, artists=((1, "Same"),)),
        track(2, Verdict.DISLIKE, artists=((2, "Same"),)),
    ]

    artists = analyze(tracks, [], [], T, now=NOW).artists

    assert sorted(a.key for a in artists) == ["1", "2"]


def test_album_tendency_skips_tracks_without_album() -> None:
    tracks = [
        track(1, Verdict.LIKE, album=(10, "LP")),
        track(2, Verdict.DISLIKE, album=(10, "LP")),
        track(3, Verdict.LIKE),
    ]

    albums = analyze(tracks, [], [], T, now=NOW).albums

    assert [(a.label, a.n_rated) for a in albums] == [("LP", 2)]


def test_tag_relationship_uses_only_reviewed_tracks() -> None:
    tracks = [track(i, Verdict.LIKE, score=5, tags=(GUITAR,)) for i in range(1, 7)]
    tracks += [track(i, Verdict.DISLIKE, score=1) for i in range(7, 13)]
    # Unreviewed: no tag, but must NOT be counted as "without guitar".
    tracks += [track(i, Verdict.LIKE, reviewed=False) for i in range(13, 20)]
    tracks.append(track(20, Verdict.LIKE, tags=(GUITAR,), reviewed=False))

    rel = analyze(tracks, [GUITAR], [], T, now=NOW).tags[0]

    assert rel.with_tag.n == 6 and rel.with_tag.rate == 1.0
    assert rel.without_tag.n == 6 and rel.without_tag.rate == 0.0
    assert rel.n_excluded_unreviewed == 1
    assert rel.like_rate_comparison.finding is Finding.HIGHER
    assert rel.like_rate_comparison.diff == pytest.approx(1.0)
    assert rel.score_comparison.finding is Finding.HIGHER
    assert rel.score_with.mean == 5.0 and rel.score_without.mean == 1.0


def test_tag_relationship_with_too_few_tracks_is_insufficient() -> None:
    tracks = [track(1, Verdict.LIKE, tags=(GUITAR,)), track(2, Verdict.DISLIKE)]

    rel = analyze(tracks, [GUITAR], [], T, now=NOW).tags[0]

    assert rel.like_rate_comparison.finding is Finding.INSUFFICIENT_DATA
    assert rel.like_rate_comparison.needed_a == 4
    assert rel.like_rate_comparison.needed_b == 4


def test_mixed_evidence_is_unclear_not_a_conclusion() -> None:
    likes = [Verdict.LIKE, Verdict.DISLIKE] * 3
    tracks = [track(i, v, tags=(GUITAR,)) for i, v in enumerate(likes, start=1)]
    tracks += [track(i, v) for i, v in enumerate(likes, start=10)]

    rel = analyze(tracks, [GUITAR], [], T, now=NOW).tags[0]

    assert rel.like_rate_comparison.finding is Finding.UNCLEAR


def test_high_low_compares_tag_prevalence() -> None:
    tracks = [track(i, Verdict.LIKE, score=5, tags=(MELANCHOLY,)) for i in range(1, 6)]
    tracks += [track(i, Verdict.DISLIKE, score=2) for i in range(6, 11)]
    tracks.append(track(11, Verdict.NEUTRAL, tags=(MELANCHOLY,)))  # neither group
    tracks.append(track(12, Verdict.LIKE, reviewed=False))

    hl = analyze(tracks, [MELANCHOLY, GUITAR], [], T, now=NOW).high_low

    assert (hl.n_liked, hl.n_disliked) == (6, 5)
    assert (hl.n_liked_reviewed, hl.n_disliked_reviewed) == (5, 5)
    assert hl.liked_score.mean == 5.0 and hl.disliked_score.mean == 2.0
    top = hl.tags[0]
    assert top.tag_name == "哀愁"
    assert top.in_liked.rate == 1.0 and top.in_disliked.rate == 0.0
    assert top.comparison.finding is Finding.HIGHER


def test_drift_uses_first_rating_at_the_time() -> None:
    def ev(track_id: int, verdict: Verdict, minutes: int) -> RatingEventRow:
        return RatingEventRow(track_id, verdict, None, BASE + timedelta(minutes=minutes))

    events = [
        ev(1, Verdict.DISLIKE, 1),
        ev(2, Verdict.DISLIKE, 2),
        ev(3, Verdict.DISLIKE, 3),
        ev(4, Verdict.LIKE, 4),
        ev(5, Verdict.LIKE, 5),
        ev(6, Verdict.LIKE, 6),
        ev(7, Verdict.LIKE, 7),
        ev(1, Verdict.LIKE, 8),  # re-rated later: does not rewrite the first window
        ev(1, Verdict.UNRATED, 9),  # clearing is not a rating change
        ev(99, Verdict.LIKE, 10),  # deleted track: ignored
    ]
    tracks = [track(i, Verdict.LIKE) for i in range(1, 8)]

    d = analyze(tracks, [], events, T, now=NOW).drift

    assert [w.like_rate.n for w in d.windows] == [3, 3, 1]
    assert [w.like_rate.k for w in d.windows] == [0, 3, 1]
    assert d.windows[0].start == BASE + timedelta(minutes=1)
    assert d.n_tracks_rerated == 1 and d.n_rating_changes == 1
    assert d.first_vs_last is not None
    assert d.first_vs_last.finding is Finding.INSUFFICIENT_DATA  # last window has 1 track


def test_report_is_json_serializable() -> None:
    report = analyze([track(1, Verdict.LIKE, tags=(GUITAR,))], [GUITAR], [], T, now=NOW)

    restored = type(report).model_validate_json(report.model_dump_json())

    assert restored == report
