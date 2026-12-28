from __future__ import annotations

import pandas as pd
import streamlit as st

from music_taste.config import AnalysisThresholds, get_settings
from music_taste.services.analysis import AnalysisService, Finding, TasteReport
from music_taste.services.analysis.report import GroupTendency
from music_taste.ui.bootstrap import open_session
from music_taste.ui.components import charts
from music_taste.ui.components.labels import (
    FINDING_LABELS,
    VERDICT_LABELS,
    fmt_diff_points,
    fmt_diff_score,
    fmt_finding,
    fmt_mean,
    fmt_rate,
    pct,
)

TITLE = "Taste Analysis"


def _render_data_quality(report: TasteReport) -> None:
    dq = report.data_quality
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("登録楽曲", dq.n_tracks)
    c2.metric("評価済み", dq.n_rated)
    c3.metric("5段階評価あり", dq.n_scored)
    c4.metric("評価済み・タグ付け完了", dq.n_rated_and_tags_reviewed)
    for note in dq.notes:
        st.info(note, icon=":material/info:")


def _render_method(t: AnalysisThresholds) -> None:
    with st.expander("分析の方法と判定基準"):
        level = f"{t.confidence_level * 100:.0f}%"
        label = FINDING_LABELS
        zero = f"±{t.practical_zero * 100:.0f}pt"
        st.markdown(
            f"""
- **好き率** = 「好き」の件数 ÷ 評価済み（好き・普通・好きではない）の件数。未評価は含めません。
- 割合の区間は Wilson 法、差の区間はブートストラップ法（{t.bootstrap_samples}回、乱数シード
  {t.random_seed}）で求めた {level} 区間です。
- 比較する両方のグループに **{t.min_group_size}件以上** あるときだけ傾向を判定します。
- 判定:
  - **{label[Finding.HIGHER]} / {label[Finding.LOWER]}**: 差の区間が0をまたがない
  - **{label[Finding.NO_PRACTICAL_DIFFERENCE]}**: 差の区間が {zero} の範囲に収まる
  - **{label[Finding.UNCLEAR]}**: それ以外
  - **{label[Finding.INSUFFICIENT_DATA]}**: 件数が足りない
- タグの比較は **タグ付け完了** の曲だけを使います。タグが付いていない曲を「その特徴がない曲」とは
  みなしません。
- ここに出る結果は相関であり、原因を示すものではありません。
"""
        )


def _render_distribution(report: TasteReport) -> None:
    dist = report.distribution
    t = report.thresholds
    left, right = st.columns([3, 2])
    with left:
        st.plotly_chart(charts.verdict_bars(dist), width="stretch")
    with right:
        st.metric("好き率", pct(dist.like_rate.rate))
        st.caption(fmt_rate(dist.like_rate, t))
        st.metric("5段階評価の平均", fmt_mean(dist.mean_score))
    st.dataframe(
        pd.DataFrame(
            {
                "評価": [VERDICT_LABELS[c.verdict] for c in dist.counts],
                "件数": [c.count for c in dist.counts],
                "全体に占める割合": [pct(c.share_of_all) for c in dist.counts],
                "評価済みに占める割合": [pct(c.share_of_rated) for c in dist.counts],
            }
        ),
        hide_index=True,
    )


def _groups_frame(groups: list[GroupTendency], t: AnalysisThresholds) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "名前": [g.label for g in groups],
            "評価済み": [g.n_rated for g in groups],
            "好き": [g.n_like for g in groups],
            "普通": [g.n_neutral for g in groups],
            "好きではない": [g.n_dislike for g in groups],
            "好き率（区間）": [fmt_rate(g.like_rate, t) for g in groups],
            "平均点": [fmt_mean(g.mean_score) for g in groups],
            "判断に必要な追加件数": [g.needed for g in groups],
        }
    )


def _render_groups(report: TasteReport) -> None:
    t = report.thresholds
    for title, groups in (("アーティスト別", report.artists), ("アルバム別", report.albums)):
        st.subheader(title)
        if not groups:
            st.caption("評価済みの曲がありません。")
            continue
        st.caption(
            f"白抜きの点は評価が{t.min_group_size}件未満で、まだ傾向を判断できないグループです。"
            "上位15件を表示しています。"
        )
        st.plotly_chart(charts.group_rate_dots(groups), width="stretch")
        st.dataframe(_groups_frame(groups, t), hide_index=True, width="stretch")
    st.caption("フィーチャリングで参加したアーティストにも、その曲の評価を数えています。")


def _render_tags(report: TasteReport) -> None:
    t = report.thresholds
    if not report.tags:
        st.info("タグがまだありません。Music Library の「タグ管理」で作成できます。")
        return
    st.plotly_chart(charts.tag_like_rate_dots(report.tags), width="stretch")
    st.dataframe(
        pd.DataFrame(
            {
                "タグ": [r.tag_name for r in report.tags],
                "タグあり 好き率": [fmt_rate(r.with_tag, t) for r in report.tags],
                "タグなし 好き率": [fmt_rate(r.without_tag, t) for r in report.tags],
                "差（区間）": [fmt_diff_points(r.like_rate_comparison) for r in report.tags],
                "判定": [fmt_finding(r.like_rate_comparison) for r in report.tags],
                "平均点 あり": [fmt_mean(r.score_with) for r in report.tags],
                "平均点 なし": [fmt_mean(r.score_without) for r in report.tags],
                "平均点の差": [fmt_diff_score(r.score_comparison) for r in report.tags],
                "タグ付け未完了で除外": [r.n_excluded_unreviewed for r in report.tags],
            }
        ),
        hide_index=True,
        width="stretch",
    )


def _render_high_low(report: TasteReport) -> None:
    hl = report.high_low
    t = report.thresholds
    c1, c2 = st.columns(2)
    c1.metric("好きな曲", f"{hl.n_liked}曲", help="うちタグ付け完了の曲だけをタグ比較に使います")
    c1.caption(f"タグ付け完了: {hl.n_liked_reviewed}曲 ・ 平均点 {fmt_mean(hl.liked_score)}")
    c2.metric("好きではない曲", f"{hl.n_disliked}曲")
    c2.caption(f"タグ付け完了: {hl.n_disliked_reviewed}曲 ・ 平均点 {fmt_mean(hl.disliked_score)}")
    if not hl.tags:
        st.info("タグがまだありません。")
        return
    st.plotly_chart(charts.tag_prevalence_dots(hl.tags), width="stretch")
    st.dataframe(
        pd.DataFrame(
            {
                "タグ": [p.tag_name for p in hl.tags],
                "好きな曲で付いた割合": [fmt_rate(p.in_liked, t) for p in hl.tags],
                "好きではない曲で付いた割合": [fmt_rate(p.in_disliked, t) for p in hl.tags],
                "差（区間）": [fmt_diff_points(p.comparison) for p in hl.tags],
                "判定": [fmt_finding(p.comparison) for p in hl.tags],
            }
        ),
        hide_index=True,
        width="stretch",
    )


def _render_drift(report: TasteReport) -> None:
    d = report.drift
    st.caption(
        f"初めて評価した順に{d.window_size}曲ずつ区切り、そのときの評価で好き率を出しています。"
        "後から評価を変えても過去の区間は書き換わりません。"
    )
    if not d.windows:
        st.info("評価履歴がまだありません。")
        return
    st.plotly_chart(charts.drift_line(d), width="stretch")
    c1, c2 = st.columns(2)
    c1.metric("評価を変更した曲", f"{d.n_tracks_rerated}曲")
    c2.metric("評価の変更回数", f"{d.n_rating_changes}回")
    if d.first_vs_last is not None:
        st.markdown(
            f"最初の区間と比べた最新の区間の好き率: **{fmt_diff_points(d.first_vs_last)}**"
            f" ・ 判定: **{fmt_finding(d.first_vs_last)}**"
        )


def render() -> None:
    st.title(TITLE)
    settings = get_settings()
    with open_session() as session:
        report = AnalysisService(session, settings.thresholds, settings.zone).build_report()

    _render_data_quality(report)
    _render_method(report.thresholds)
    tabs = st.tabs(
        ["評価分布", "アーティスト・アルバム", "タグと評価", "好き vs 好きではない", "嗜好の変化"]
    )
    with tabs[0]:
        _render_distribution(report)
    with tabs[1]:
        _render_groups(report)
    with tabs[2]:
        _render_tags(report)
    with tabs[3]:
        _render_high_low(report)
    with tabs[4]:
        _render_drift(report)
