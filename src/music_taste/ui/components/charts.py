"""Plotly figures for the analysis pages.

Color rules (validated with the dataviz palette checker):
- Verdicts are a polarity: like = blue, dislike = red, neutral = gray midpoint. Bars are
  always labeled on the axis, so identity never relies on color alone.
- Two-group comparisons use categorical slots 1 and 2 (blue, orange), or blue/red when
  the groups are liked vs disliked.
- Every chart shows sample sizes in hover text; intervals are drawn as error bars.
"""

from __future__ import annotations

from collections.abc import Sequence

import plotly.graph_objects as go

from music_taste.database.models import Verdict
from music_taste.services.analysis.report import (
    Distribution,
    Drift,
    GroupTendency,
    RateEstimate,
    TagPrevalence,
    TagRelationship,
)
from music_taste.ui.components.labels import VERDICT_LABELS

BLUE = "#2a78d6"
ORANGE = "#eb6834"
RED = "#e34948"
GRAY = "#898781"
LIGHT_GRAY = "#c3c2b7"

VERDICT_COLORS = {
    Verdict.LIKE: BLUE,
    Verdict.NEUTRAL: GRAY,
    Verdict.DISLIKE: RED,
    Verdict.UNRATED: LIGHT_GRAY,
}

_FONT = {"family": "sans-serif", "size": 13}


def _layout(fig: go.Figure, *, height: int, x_title: str = "", y_title: str = "") -> go.Figure:
    fig.update_layout(
        height=height,
        margin={"l": 8, "r": 16, "t": 24, "b": 8},
        font=_FONT,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        hoverlabel={"font_size": 13},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.02, "x": 0},
        bargap=0.35,
    )
    fig.update_xaxes(title_text=x_title, showgrid=False, zeroline=False)
    fig.update_yaxes(title_text=y_title, gridcolor="rgba(137,135,129,0.2)", zeroline=False)
    return fig


def _error(estimate: RateEstimate) -> tuple[float, float]:
    if estimate.rate is None or estimate.ci_low is None or estimate.ci_high is None:
        return 0.0, 0.0
    return estimate.ci_high - estimate.rate, estimate.rate - estimate.ci_low


def verdict_bars(dist: Distribution) -> go.Figure:
    verdicts = [c.verdict for c in dist.counts]
    counts = [c.count for c in dist.counts]
    fig = go.Figure(
        go.Bar(
            x=[VERDICT_LABELS[v] for v in verdicts],
            y=counts,
            marker={"color": [VERDICT_COLORS[v] for v in verdicts], "cornerradius": 4},
            text=counts,
            textposition="outside",
            textfont={"color": "#52514e"},
            hovertemplate="%{x}: %{y}件<extra></extra>",
            cliponaxis=False,
        )
    )
    return _layout(fig, height=280, y_title="曲数")


def group_rate_dots(groups: Sequence[GroupTendency], *, limit: int = 15) -> go.Figure:
    """Like-rate per artist/album with its interval. Small groups are drawn hollow."""
    shown = list(groups[:limit])[::-1]  # largest group at the top
    labels = [f"{g.label}（n={g.n_rated}）" for g in shown]
    rates = [g.like_rate.rate or 0.0 for g in shown]
    errors = [_error(g.like_rate) for g in shown]
    fig = go.Figure(
        go.Scatter(
            x=rates,
            y=labels,
            mode="markers",
            marker={
                "size": 10,
                "color": [BLUE if g.sufficient else "rgba(0,0,0,0)" for g in shown],
                "line": {"color": BLUE, "width": 2},
            },
            error_x={
                "type": "data",
                "symmetric": False,
                "array": [e[0] for e in errors],
                "arrayminus": [e[1] for e in errors],
                "color": BLUE,
                "thickness": 2,
                "width": 4,
            },
            customdata=[[g.n_rated, g.n_like, g.needed] for g in shown],
            hovertemplate=(
                "%{y}<br>好き率 %{x:.0%}（%{customdata[1]}/%{customdata[0]}）"
                "<br>判断に必要な追加件数: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    fig.update_xaxes(range=[-0.02, 1.02], tickformat=".0%")
    return _layout(fig, height=max(220, 34 * len(shown) + 60), x_title="好き率")


def _two_group_dots(
    labels: list[str],
    series: list[tuple[str, str, str, list[RateEstimate]]],
    *,
    metric: str,
) -> go.Figure:
    """One row per label, one marker per group, each with its interval."""
    fig = go.Figure()
    for name, color, symbol, estimates in series:
        errors = [_error(e) for e in estimates]
        fig.add_trace(
            go.Scatter(
                name=name,
                x=[e.rate for e in estimates],
                y=labels,
                mode="markers",
                marker={"size": 10, "color": color, "symbol": symbol},
                error_x={
                    "type": "data",
                    "symmetric": False,
                    "array": [e[0] for e in errors],
                    "arrayminus": [e[1] for e in errors],
                    "color": color,
                    "thickness": 2,
                    "width": 4,
                },
                customdata=[[e.k, e.n] for e in estimates],
                hovertemplate=(
                    f"%{{y}}・{name}<br>{metric} %{{x:.0%}}"
                    "（%{customdata[0]}/%{customdata[1]}）<extra></extra>"
                ),
            )
        )
    fig.update_xaxes(range=[-0.02, 1.02], tickformat=".0%")
    fig.update_layout(scattermode="group")
    return _layout(fig, height=max(240, 48 * len(labels) + 80), x_title=metric)


def tag_like_rate_dots(tags: Sequence[TagRelationship]) -> go.Figure:
    """Like-rate with vs without each tag (tag-reviewed tracks only)."""
    shown = list(tags)[::-1]
    return _two_group_dots(
        [t.tag_name for t in shown],
        [
            ("タグあり", BLUE, "circle", [t.with_tag for t in shown]),
            ("タグなし", ORANGE, "diamond", [t.without_tag for t in shown]),
        ],
        metric="好き率",
    )


def tag_prevalence_dots(tags: Sequence[TagPrevalence]) -> go.Figure:
    """Share of liked vs disliked tracks that carry each tag."""
    shown = list(tags)[::-1]
    return _two_group_dots(
        [t.tag_name for t in shown],
        [
            ("好きな曲", BLUE, "circle", [t.in_liked for t in shown]),
            ("好きではない曲", RED, "diamond", [t.in_disliked for t in shown]),
        ],
        metric="タグが付いた曲の割合",
    )


def drift_line(drift: Drift) -> go.Figure:
    windows = drift.windows
    size = drift.window_size
    labels = [f"{w.index * size + 1}〜{w.index * size + w.like_rate.n}件目" for w in windows]
    rates = [w.like_rate.rate for w in windows]
    errors = [_error(w.like_rate) for w in windows]
    fig = go.Figure(
        go.Scatter(
            x=labels,
            y=rates,
            mode="lines+markers",
            line={"color": BLUE, "width": 2},
            marker={"size": 9, "color": BLUE},
            error_y={
                "type": "data",
                "symmetric": False,
                "array": [e[0] for e in errors],
                "arrayminus": [e[1] for e in errors],
                "color": BLUE,
                "thickness": 2,
                "width": 4,
            },
            customdata=[
                [w.like_rate.k, w.like_rate.n, w.start.date().isoformat(), w.end.date().isoformat()]
                for w in windows
            ],
            hovertemplate=(
                "%{x}（%{customdata[2]}〜%{customdata[3]}）<br>"
                "好き率 %{y:.0%}（%{customdata[0]}/%{customdata[1]}）<extra></extra>"
            ),
        )
    )
    fig.update_yaxes(range=[-0.02, 1.02], tickformat=".0%")
    return _layout(fig, height=320, x_title="初回評価の順番", y_title="好き率")
