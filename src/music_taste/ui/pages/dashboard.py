from __future__ import annotations

from datetime import UTC

import pandas as pd
import streamlit as st

from music_taste.config import get_settings
from music_taste.services.analysis import AnalysisService
from music_taste.services.library import LibraryService
from music_taste.ui.bootstrap import open_session
from music_taste.ui.components import charts
from music_taste.ui.components.labels import VERDICT_LABELS, fmt_rate, pct

TITLE = "Dashboard"
RECENT_LIMIT = 10


def render() -> None:
    st.title(TITLE)
    settings = get_settings()
    with open_session() as session:
        report = AnalysisService(session, settings.thresholds, settings.zone).build_report()
        tracks = LibraryService(session).list_tracks()

    dq = report.data_quality
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("登録楽曲", dq.n_tracks)
    c2.metric("評価済み", dq.n_rated)
    c3.metric("評価待ち", dq.n_unrated)
    c4.metric("好き率", pct(report.distribution.like_rate.rate))
    if report.distribution.like_rate.n:
        st.caption(f"好き率: {fmt_rate(report.distribution.like_rate, settings.thresholds)}")

    if dq.n_tracks == 0:
        st.info(
            "まだ曲がありません。Music Library の「曲を登録」から追加してください。",
            icon=":material/library_add:",
        )
        return

    left, right = st.columns([3, 2])
    with left:
        st.subheader("評価分布")
        st.plotly_chart(charts.verdict_bars(report.distribution), width="stretch")
    with right:
        st.subheader("最近の評価")
        recent = sorted(
            (t for t in tracks if t.rated_at is not None),
            key=lambda t: t.rated_at or t.created_at,
            reverse=True,
        )[:RECENT_LIMIT]
        if recent:
            st.dataframe(
                pd.DataFrame(
                    {
                        "日時": [
                            t.rated_at.astimezone(UTC).strftime("%Y-%m-%d %H:%M")
                            if t.rated_at
                            else ""
                            for t in recent
                        ],
                        "曲名": [t.title for t in recent],
                        "評価": [VERDICT_LABELS[t.verdict] for t in recent],
                    }
                ),
                hide_index=True,
                width="stretch",
            )
            st.caption("日時はUTCです。")
        else:
            st.caption("まだ評価がありません。")

    st.subheader("最近のAI分析")
    st.caption("AI分析は Phase 5 で実装予定です。")
