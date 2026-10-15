"""Rating and tag form shared by the library editor and the rating queue."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import streamlit as st

from music_taste.database.models import MetadataSource, Verdict
from music_taste.services.library import TagSummary, TrackSummary
from music_taste.ui.components.labels import ORIGIN_LABELS, SPOTIFY_ATTRIBUTION, VERDICT_LABELS

NO_SCORE = "なし"
SCORE_OPTIONS: list[str | int] = [NO_SCORE, 1, 2, 3, 4, 5]


@dataclass(frozen=True)
class EditorResult:
    verdict: Verdict
    score: int | None
    comment: str | None
    tag_ids: list[int]
    tags_reviewed: bool


def render_track_header(track: TrackSummary) -> None:
    if track.image_url:
        cover, body = st.columns([1, 5])
        cover.image(track.image_url, width=96)
    else:
        body = st.container()
    body.markdown(f"### {track.title}")
    body.caption(" / ".join(filter(None, [", ".join(track.artists), track.album])))
    origins = "、".join(ORIGIN_LABELS[o] for o in track.origins)
    meta = [f"ID: {track.pseudonym}", f"登録元: {origins or '-'}"]
    if track.spotify_url:
        meta.append(f"[Spotifyで開く]({track.spotify_url})")
    body.caption(" ・ ".join(meta))
    if track.metadata_source is MetadataSource.SPOTIFY:
        body.caption(SPOTIFY_ATTRIBUTION)


def render_track_editor(
    track: TrackSummary,
    tags: Sequence[TagSummary],
    *,
    key: str,
    submit_label: str,
    force_reviewed: bool = False,
) -> EditorResult | None:
    """Returns the form values when submitted, otherwise None."""
    tag_names = {t.id: t.name for t in tags}
    with st.form(key=key, clear_on_submit=False, border=True):
        verdict_options = [Verdict.LIKE, Verdict.NEUTRAL, Verdict.DISLIKE, Verdict.UNRATED]
        verdict = st.radio(
            "評価",
            verdict_options,
            index=verdict_options.index(track.verdict),
            format_func=lambda v: VERDICT_LABELS[v],
            horizontal=True,
        )
        score = st.select_slider(
            "5段階評価（任意）",
            options=SCORE_OPTIONS,
            value=track.score if track.score is not None else NO_SCORE,
        )
        tag_ids = st.multiselect(
            "主観タグ",
            options=list(tag_names),
            default=[t for t in track.tag_ids if t in tag_names],
            format_func=lambda tid: tag_names[tid],
            help="あなたが感じた特徴です。客観的な音響特徴ではありません。",
        )
        if force_reviewed:
            reviewed = True
            st.caption(
                "保存すると「タグ付け完了」になります。付けなかったタグは"
                "「この曲には当てはまらない」として分析に使われます。"
            )
        else:
            reviewed = st.checkbox(
                "タグ付け完了（付けなかったタグは当てはまらないものとして分析する）",
                value=track.tags_reviewed,
            )
        comment = st.text_area("コメント（任意）", value=track.comment or "", height=80)
        if not st.form_submit_button(submit_label, type="primary"):
            return None
    return EditorResult(
        verdict=verdict,
        score=None if score == NO_SCORE else int(score),
        comment=comment or None,
        tag_ids=list(tag_ids),
        tags_reviewed=reviewed,
    )
