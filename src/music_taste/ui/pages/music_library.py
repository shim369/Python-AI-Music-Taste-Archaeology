from __future__ import annotations

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from music_taste.database.models import Verdict
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.data_admin.export import tracks_to_csv
from music_taste.services.library import (
    DuplicateTrackError,
    LibraryError,
    LibraryService,
    TrackFilter,
    TrackSummary,
)
from music_taste.ui.bootstrap import open_session
from music_taste.ui.components.labels import ORIGIN_LABELS, SPOTIFY_ATTRIBUTION, VERDICT_LABELS
from music_taste.ui.components.track_editor import (
    EditorResult,
    render_track_editor,
    render_track_header,
)

TITLE = "Music Library"
_SKIPPED_KEY = "queue_skipped_ids"
_FLASH_KEY = "library_flash"


def _flash(message: str) -> None:
    st.session_state[_FLASH_KEY] = message


def _show_flash() -> None:
    if message := st.session_state.pop(_FLASH_KEY, None):
        st.success(message, icon=":material/check:")


def _validation_message(error: ValidationError) -> str:
    return "入力内容を確認してください: " + "; ".join(
        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors()
    )


def _save_editor(track_id: int, result: EditorResult) -> None:
    with open_session() as session:
        library = LibraryService(session)
        library.rate_track(
            track_id,
            RatingInput(verdict=result.verdict, score=result.score, comment=result.comment),
        )
        library.set_track_tags(track_id, result.tag_ids, reviewed=result.tags_reviewed)


# --- Tabs -----------------------------------------------------------------


def _tracks_frame(tracks: list[TrackSummary]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ID": [t.pseudonym for t in tracks],
            "曲名": [t.title for t in tracks],
            "アーティスト": [", ".join(t.artists) for t in tracks],
            "アルバム": [t.album or "" for t in tracks],
            "評価": [VERDICT_LABELS[t.verdict] for t in tracks],
            "点数": [t.score for t in tracks],
            "タグ": [", ".join(t.tags) for t in tracks],
            "タグ付け完了": [t.tags_reviewed for t in tracks],
            "登録元": ["、".join(ORIGIN_LABELS[o] for o in t.origins) for t in tracks],
            "Spotify": [t.spotify_url for t in tracks],
        }
    )


def _render_list_tab() -> None:
    with open_session() as session:
        library = LibraryService(session)
        tags = library.list_tags()
        all_tracks = library.list_tracks()

    tag_names = {t.id: t.name for t in tags}
    c1, c2, c3, c4 = st.columns([3, 3, 3, 2], vertical_alignment="bottom")
    text = c1.text_input("検索（曲名・アーティスト・アルバム）")
    verdicts = c2.multiselect("評価", list(VERDICT_LABELS), format_func=lambda v: VERDICT_LABELS[v])
    tag_ids = c3.multiselect(
        "タグ（すべて含む）", list(tag_names), format_func=lambda i: tag_names[i]
    )
    unreviewed = c4.toggle("タグ付け未完了のみ")
    track_filter = TrackFilter(
        text=text,
        verdicts=frozenset(verdicts),
        tag_ids=frozenset(tag_ids),
        tags_unreviewed_only=unreviewed,
    )
    tracks = [t for t in all_tracks if track_filter.matches(t)]

    st.caption(f"{len(tracks)} / {len(all_tracks)} 曲を表示中。行を選ぶと下で編集できます。")
    selection = st.dataframe(
        _tracks_frame(tracks),
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="library_table",
        column_config={
            "点数": st.column_config.NumberColumn(format="%d"),
            "Spotify": st.column_config.LinkColumn(display_text="開く"),
        },
    )
    if any(t.spotify_url for t in tracks):
        st.caption(SPOTIFY_ATTRIBUTION)
    st.download_button(
        "CSVでエクスポート（全曲）",
        data=tracks_to_csv(all_tracks),
        file_name="music_taste_library.csv",
        mime="text/csv",
        icon=":material/download:",
        disabled=not all_tracks,
    )

    rows = selection.selection.rows if selection else []
    if not rows:
        return
    track = tracks[rows[0]]
    st.divider()
    render_track_header(track)
    result = render_track_editor(track, tags, key=f"edit_{track.id}", submit_label="保存")
    if result is not None:
        try:
            _save_editor(track.id, result)
        except (LibraryError, ValidationError) as exc:
            st.error(str(exc))
        else:
            _flash(f"「{track.title}」を保存しました。")
            st.rerun()

    with st.expander("この曲を削除"):
        st.warning("評価・タグ付け・評価履歴も削除されます。タグそのものは残ります。")
        confirm = st.checkbox("削除することを確認しました", key=f"confirm_delete_{track.id}")
        if st.button("削除する", disabled=not confirm, key=f"delete_{track.id}"):
            with open_session() as session:
                LibraryService(session).delete_track(track.id)
            _flash(f"「{track.title}」を削除しました。")
            st.rerun()


def _render_queue_tab() -> None:
    skipped: list[int] = st.session_state.setdefault(_SKIPPED_KEY, [])
    with open_session() as session:
        library = LibraryService(session)
        track = library.next_in_queue(skip_ids=skipped)
        remaining = library.queue_size()
        tags = library.list_tags()

    st.caption(f"未評価: {remaining} 曲（このセッションでスキップ: {len(skipped)} 曲）")
    if track is None:
        st.info("評価待ちの曲はありません。", icon=":material/done_all:")
        if skipped and st.button("スキップした曲をもう一度表示"):
            skipped.clear()
            st.rerun()
        return

    render_track_header(track)
    result = render_track_editor(
        track, tags, key=f"queue_{track.id}", submit_label="保存して次へ", force_reviewed=True
    )
    if result is not None:
        if result.verdict is Verdict.UNRATED:
            st.warning("評価を選んでください。後回しにする場合は「スキップ」を使ってください。")
        else:
            try:
                with open_session() as session:
                    LibraryService(session).submit_queue_item(
                        track.id,
                        RatingInput(
                            verdict=result.verdict, score=result.score, comment=result.comment
                        ),
                        result.tag_ids,
                    )
            except (LibraryError, ValidationError) as exc:
                st.error(str(exc))
            else:
                _flash(f"「{track.title}」を評価しました。")
                st.rerun()
    if st.button("スキップ", icon=":material/skip_next:"):
        skipped.append(track.id)
        st.rerun()


def _render_add_tab() -> None:
    st.caption("Spotifyにない曲を手動で登録します。Spotify連携後は検索から登録できます。")
    with st.form("add_track", clear_on_submit=True):
        title = st.text_input("曲名 *")
        artists_raw = st.text_area(
            "アーティスト *（1行に1人。1行目がメインアーティスト）", height=80
        )
        album = st.text_input("アルバム（任意）")
        submitted = st.form_submit_button("登録", type="primary")
    if not submitted:
        return
    artists = [line.strip() for line in artists_raw.splitlines() if line.strip()]
    try:
        data = ManualTrackInput(title=title, artists=artists, album=album)
        with open_session() as session:
            result = LibraryService(session).add_manual_track(data)
    except ValidationError as exc:
        st.error(_validation_message(exc))
        return
    except DuplicateTrackError as exc:
        st.error(f"{exc}（ID: T{exc.existing_track_id:04d}）")
        return
    st.success(f"「{result.track.title}」を登録しました（ID: {result.track.pseudonym}）。")
    if result.possible_duplicates:
        names = "、".join(f"{t.title}（{t.pseudonym}）" for t in result.possible_duplicates)
        st.warning(
            f"別バージョンの可能性がある曲があります: {names}。"
            "同じ曲であれば、どちらかを削除してください。"
        )


def _render_tags_tab() -> None:
    with open_session() as session:
        tags = LibraryService(session).list_tags()
    st.caption(
        "タグはあなた自身の主観的な評価軸です（例: メロディー、哀愁、ギターの質感）。"
        "自由に追加・編集できます。"
    )

    with st.form("create_tag", clear_on_submit=True):
        c1, c2 = st.columns([2, 3])
        name = c1.text_input("新しいタグ")
        description = c2.text_input("説明（任意）")
        if st.form_submit_button("追加"):
            try:
                with open_session() as session:
                    LibraryService(session).create_tag(TagInput(name=name, description=description))
            except ValidationError as exc:
                st.error(_validation_message(exc))
            except LibraryError as exc:
                st.error(str(exc))
            else:
                _flash(f"タグ「{name.strip()}」を追加しました。")
                st.rerun()

    if not tags:
        st.info("タグはまだありません。")
        return

    st.dataframe(
        pd.DataFrame(
            {
                "タグ": [t.name for t in tags],
                "説明": [t.description or "" for t in tags],
                "曲数": [t.track_count for t in tags],
            }
        ),
        hide_index=True,
        width="stretch",
    )

    by_id = {t.id: t for t in tags}
    target_id = st.selectbox(
        "編集するタグ", list(by_id), format_func=lambda i: by_id[i].name, key="tag_target"
    )
    target = by_id[target_id]
    edit, merge, delete = st.tabs(["名前・説明を変更", "別のタグに統合", "削除"])
    with edit, st.form(f"edit_tag_{target.id}"):
        new_name = st.text_input("タグ名", value=target.name)
        new_desc = st.text_input("説明", value=target.description or "")
        if st.form_submit_button("変更を保存"):
            try:
                with open_session() as session:
                    LibraryService(session).update_tag(
                        target.id, TagInput(name=new_name, description=new_desc)
                    )
            except ValidationError as exc:
                st.error(_validation_message(exc))
            except LibraryError as exc:
                st.error(str(exc))
            else:
                _flash("タグを更新しました。")
                st.rerun()
    with merge:
        others = [t for t in tags if t.id != target.id]
        if not others:
            st.caption("統合先のタグがありません。")
        else:
            dest = st.selectbox(
                f"「{target.name}」の付いた曲を移す先",
                [t.id for t in others],
                format_func=lambda i: by_id[i].name,
                key=f"merge_dest_{target.id}",
            )
            st.caption(f"統合後、「{target.name}」は削除されます。")
            if st.button("統合する", key=f"merge_{target.id}"):
                with open_session() as session:
                    LibraryService(session).merge_tags(target.id, dest)
                _flash(f"「{target.name}」を「{by_id[dest].name}」に統合しました。")
                st.rerun()
    with delete:
        st.warning(f"「{target.name}」を{target.track_count}曲から外し、タグを削除します。")
        confirm = st.checkbox("削除することを確認しました", key=f"confirm_tag_{target.id}")
        if st.button("削除する", disabled=not confirm, key=f"delete_tag_{target.id}"):
            with open_session() as session:
                LibraryService(session).delete_tag(target.id)
            _flash(f"タグ「{target.name}」を削除しました。")
            st.rerun()


def render() -> None:
    st.title(TITLE)
    _show_flash()
    library_tab, queue_tab, add_tab, tags_tab = st.tabs(
        ["楽曲一覧", "評価キュー", "曲を登録", "タグ管理"]
    )
    with library_tab:
        _render_list_tab()
    with queue_tab:
        _render_queue_tab()
    with add_tab:
        _render_add_tab()
    with tags_tab:
        _render_tags_tab()
