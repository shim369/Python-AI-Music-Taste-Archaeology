from __future__ import annotations

from music_taste.database.models import Verdict
from music_taste.services.analysis import RatingEventRow, analyze
from music_taste.ui.components import charts
from tests.factories import GUITAR, MELANCHOLY, NOW, T, track


def sample_report():  # type: ignore[no-untyped-def]
    tracks = [track(i, Verdict.LIKE, score=5, tags=(GUITAR,), album=(1, "LP")) for i in range(1, 7)]
    tracks += [track(i, Verdict.DISLIKE, artists=((2, "B"),)) for i in range(7, 10)]
    events = [RatingEventRow(t.id, t.verdict, t.score, NOW) for t in tracks]
    return analyze(tracks, [GUITAR, MELANCHOLY], events, T, now=NOW)


def test_all_charts_build_with_data() -> None:
    report = sample_report()

    figures = [
        charts.verdict_bars(report.distribution),
        charts.group_rate_dots(report.artists),
        charts.tag_like_rate_dots(report.tags),
        charts.tag_prevalence_dots(report.high_low.tags),
        charts.drift_line(report.drift),
    ]

    for fig in figures:
        assert fig.data, fig
        assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)"


def test_verdict_bars_use_polarity_colors_in_fixed_order() -> None:
    fig = charts.verdict_bars(sample_report().distribution)

    bar = fig.data[0]
    assert list(bar.x) == ["好き", "普通", "好きではない", "未評価"]
    assert list(bar.marker.color) == [charts.BLUE, charts.GRAY, charts.RED, charts.LIGHT_GRAY]


def test_small_groups_are_drawn_hollow() -> None:
    report = sample_report()

    fig = charts.group_rate_dots(report.artists)

    fills = dict(zip(fig.data[0].y, fig.data[0].marker.color, strict=True))
    assert fills["Artist（n=6）"] == charts.BLUE
    assert fills["B（n=3）"] == "rgba(0,0,0,0)"


def test_tag_with_no_reviewed_tracks_has_no_point() -> None:
    fig = charts.tag_like_rate_dots(sample_report().tags)

    with_tag = dict(zip(fig.data[0].y, fig.data[0].x, strict=True))
    assert with_tag["哀愁"] is None
    assert with_tag["ギターの質感"] == 1.0
