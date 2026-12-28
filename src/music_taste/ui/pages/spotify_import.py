from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st

from music_taste.config import Settings, get_settings
from music_taste.database.base import utc_now
from music_taste.database.models import TrackOriginKind
from music_taste.schemas.spotify import SpotifyTrack, TrackPage
from music_taste.services.data_admin.export import tracks_to_csv
from music_taste.services.library import LibraryService
from music_taste.services.spotify.auth import PENDING_TTL
from music_taste.services.spotify.client import SEARCH_LIMIT_MAX
from music_taste.services.spotify.disconnect import disconnect_spotify, preview_disconnect
from music_taste.services.spotify.errors import SpotifyAuthError, SpotifyError
from music_taste.services.spotify.factory import SpotifyServices, open_spotify, token_store
from music_taste.services.spotify.importer import (
    LIBRARY_SOURCES,
    ImportSummary,
    SpotifyImporter,
    fetch_library_source,
)
from music_taste.ui.bootstrap import get_engine, open_session
from music_taste.ui.components.labels import ORIGIN_LABELS, SPOTIFY_ATTRIBUTION
from music_taste.ui.components.spotify import flash, show_flash

TITLE = "Spotify Import"
_LOGIN_URL_KEY = "spotify_login_url"
_SEARCH_KEY = "spotify_search_state"
_IMPORT_RESULT_KEY = "spotify_import_result"
SAVED_MAX_DEFAULT = 200
SAVED_MAX_LIMIT = 2000


def render() -> None:
    st.title(TITLE)
    show_flash()
    settings = get_settings()
    if not settings.spotify_enabled:
        _render_setup_help()
        return

    token = token_store(settings, get_engine()).load()
    if token is None:
        _render_login(settings)
        _render_disconnect(settings, connected=False)
        return

    st.success(
        f"Spotify に接続中: {token.display_name or 'アカウント名は未取得'}",
        icon=":material/link:",
    )
    st.caption(
        f"{SPOTIFY_ATTRIBUTION}。取り込んだ曲は「評価待ち」になります。"
        "評価は Music Library の「評価キュー」で行ってください。"
    )
    search, library, disconnect = st.tabs(["検索して登録", "ライブラリから取り込み", "連携解除"])
    with search:
        _render_search(settings)
    with library:
        _render_library_import(settings)
    with disconnect:
        _render_disconnect(settings, connected=True)


# --- Not configured / logged out ------------------------------------------


def _render_setup_help() -> None:
    st.info(
        "Spotify 連携は未設定です。手動登録だけでも使えます。",
        icon=":material/info:",
    )
    st.markdown(
        "連携するには:\n"
        "1. [Spotify for Developers](https://developer.spotify.com/dashboard) でアプリを作成する"
        "（Redirect URI は `http://127.0.0.1:8501/`、API は Web API）\n"
        "2. `.env` に `MUSIC_TASTE_SPOTIFY_CLIENT_ID=<Client ID>` を書く\n"
        "3. アプリを再起動する\n\n"
        "Client Secret は使いません（PKCE 方式）。"
    )


def _login_url(settings: Settings) -> str:
    """Reuse one pending login per browser session instead of creating one per rerun."""
    cached: tuple[str, datetime] | None = st.session_state.get(_LOGIN_URL_KEY)
    if cached is not None and cached[1] > utc_now():
        return cached[0]
    with open_session() as session, open_spotify(settings, session) as spotify:
        url = spotify.auth.begin_login(session)
    st.session_state[_LOGIN_URL_KEY] = (url, utc_now() + PENDING_TTL - timedelta(minutes=1))
    return url


def _render_login(settings: Settings) -> None:
    st.info("Spotify にログインすると、検索と取り込みができます。", icon=":material/login:")
    try:
        url = _login_url(settings)
    except SpotifyError as exc:
        st.error(str(exc))
        return
    st.link_button("Spotify でログイン", url, type="primary", icon=":material/open_in_new:")
    st.caption(
        "要求する権限は読み取り専用の3つです（保存済みの曲・よく聴く曲・最近再生した曲）。"
        "ライブラリやプレイリストを変更する権限は要求しません。"
    )


# --- Actions --------------------------------------------------------------


def _with_spotify[R](
    settings: Settings, action: Callable[[SpotifyServices, SpotifyImporter], R]
) -> R | None:
    """Run one Spotify action in its own unit of work and show errors in the page."""
    try:
        with open_session() as session, open_spotify(settings, session) as spotify:
            return action(spotify, SpotifyImporter(session))
    except SpotifyAuthError as exc:
        st.session_state.pop(_LOGIN_URL_KEY, None)
        st.warning(f"{exc}", icon=":material/lock:")
    except SpotifyError as exc:
        st.error(str(exc), icon=":material/error:")
    return None


# --- Search ---------------------------------------------------------------


def _render_search(settings: Settings) -> None:
    with st.form("spotify_search"):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        query = c1.text_input("曲名・アーティスト名で検索")
        if c2.form_submit_button("検索", type="primary", icon=":material/search:"):
            st.session_state[_SEARCH_KEY] = (query.strip(), 0)

    current: tuple[str, int] | None = st.session_state.get(_SEARCH_KEY)
    if not current or not current[0]:
        st.caption(f"Spotify の検索は1回あたり最大{SEARCH_LIMIT_MAX}件です。")
        return
    query, offset = current

    def search(spotify: SpotifyServices, importer: SpotifyImporter) -> tuple[TrackPage, set[str]]:
        page = spotify.client.search_tracks(query, offset=offset)
        known = importer.known_spotify_ids([t.id for t in page.items if t.id])
        return page, known

    result = _with_spotify(settings, search)
    if result is None:
        return
    page, known = result
    if not page.items:
        st.info("見つかりませんでした。")
        return

    end = offset + len(page.items)
    st.caption(f"{offset + 1}〜{end} 件目 / 約 {page.total} 件")
    for track in page.items:
        _render_search_result(settings, track, in_library=track.id in known)

    prev_col, next_col = st.columns(2)
    if prev_col.button("前の10件", disabled=offset == 0, icon=":material/chevron_left:"):
        st.session_state[_SEARCH_KEY] = (query, max(0, offset - SEARCH_LIMIT_MAX))
        st.rerun()
    if next_col.button("次の10件", disabled=end >= page.total, icon=":material/chevron_right:"):
        st.session_state[_SEARCH_KEY] = (query, end)
        st.rerun()


def _render_search_result(settings: Settings, track: SpotifyTrack, *, in_library: bool) -> None:
    with st.container(border=True):
        cover, body, action = st.columns([1, 6, 2], vertical_alignment="center")
        image = track.album.best_image_url(64) if track.album else None
        if image:
            cover.image(image, width=64)
        body.markdown(f"**{track.name}**")
        album = track.album.name if track.album else None
        body.caption(" / ".join(filter(None, [", ".join(a.name for a in track.artists), album])))
        if track.spotify_url:
            body.caption(f"[Spotifyで開く]({track.spotify_url})")
        if in_library:
            action.button("登録済み", key=f"sp_add_{track.id}", disabled=True)
        elif action.button("登録", key=f"sp_add_{track.id}", type="primary"):
            _add_search_result(settings, track)


def _add_search_result(settings: Settings, track: SpotifyTrack) -> None:
    def add(_spotify: SpotifyServices, importer: SpotifyImporter) -> ImportSummary:
        return importer.import_tracks([track], TrackOriginKind.SEARCH)

    summary = _with_spotify(settings, add)
    if summary is None:
        return
    if summary.skipped:
        st.warning("この曲は登録できませんでした（ローカルファイルなど）。")
        return
    note = "（手動登録した曲に Spotify の情報を紐付けました）" if summary.linked else ""
    flash("success", f"「{track.name}」を登録しました{note}。評価キューで評価できます。")
    st.rerun()


# --- Library import -------------------------------------------------------


def _render_library_import(settings: Settings) -> None:
    st.caption(
        "あなたの Spotify ライブラリから曲を「評価待ち」として取り込みます。"
        "順位・再生回数・再生日時は保存しません。同じ曲を何度取り込んでも重複しません。"
    )
    with st.form("spotify_import"):
        selected = [
            origin
            for origin in LIBRARY_SOURCES
            if st.checkbox(
                _SOURCE_HELP[origin], value=origin is TrackOriginKind.SAVED, key=f"src_{origin}"
            )
        ]
        saved_max = st.number_input(
            "保存済みの曲の最大件数（新しい順）",
            min_value=50,
            max_value=SAVED_MAX_LIMIT,
            value=SAVED_MAX_DEFAULT,
            step=50,
        )
        submitted = st.form_submit_button("取り込む", type="primary", icon=":material/download:")

    if submitted:
        if not selected:
            st.warning("取り込み元を1つ以上選んでください。")
        else:
            _run_import(settings, selected, int(saved_max))

    results: list[tuple[TrackOriginKind, ImportSummary]] | None = st.session_state.get(
        _IMPORT_RESULT_KEY
    )
    if results:
        st.subheader("取り込み結果")
        st.dataframe(
            pd.DataFrame(
                {
                    "取り込み元": [ORIGIN_LABELS[o] for o, _ in results],
                    "新規": [s.created for _, s in results],
                    "手動登録に紐付け": [s.linked for _, s in results],
                    "登録済み": [s.existing for _, s in results],
                    "スキップ": [s.skipped for _, s in results],
                }
            ),
            hide_index=True,
            width="stretch",
        )
        st.caption("スキップはローカルファイルなど、Spotify の ID がない曲です。")


_SOURCE_HELP: dict[TrackOriginKind, str] = {
    TrackOriginKind.SAVED: "保存済みの曲（いいねした曲）",
    TrackOriginKind.TOP_SHORT: "よく聴く曲（直近4週間・最大50曲）",
    TrackOriginKind.TOP_MEDIUM: "よく聴く曲（直近6か月・最大50曲）",
    TrackOriginKind.TOP_LONG: "よく聴く曲（直近1年・最大50曲）",
    TrackOriginKind.RECENT: "最近再生した曲（最大50曲）",
}


def _run_import(settings: Settings, origins: list[TrackOriginKind], saved_max: int) -> None:
    """Each source commits on its own so a later failure keeps the earlier results."""
    results: list[tuple[TrackOriginKind, ImportSummary]] = []
    with st.status("Spotify から取り込み中…", expanded=True) as status:
        for origin in origins:
            status.write(f"{ORIGIN_LABELS[origin]} を取得しています")

            def one(
                spotify: SpotifyServices, importer: SpotifyImporter, o: TrackOriginKind = origin
            ) -> ImportSummary:
                tracks = fetch_library_source(spotify.client, o, saved_max=saved_max)
                return importer.import_tracks(tracks, o)

            summary = _with_spotify(settings, one)
            if summary is None:
                status.update(label="取り込みを中断しました", state="error")
                break
            results.append((origin, summary))
        else:
            status.update(label="取り込みが完了しました", state="complete", expanded=False)
    st.session_state[_IMPORT_RESULT_KEY] = results


# --- Disconnect -----------------------------------------------------------


def _render_disconnect(settings: Settings, *, connected: bool) -> None:
    with open_session() as session:
        preview = preview_disconnect(session)
        all_tracks = LibraryService(session).list_tracks()
    has_data = preview.spotify_tracks > 0 or preview.linked_manual_tracks > 0
    if not connected and not has_data:
        return

    container = st.container() if connected else st.expander("Spotify 由来のデータを削除")
    with container:
        st.warning(
            "連携を解除すると、次の処理を行います。元には戻せません。\n\n"
            "- 保存している Spotify のログイン情報（トークン）を削除\n"
            f"- Spotify から取り込んだ曲 {preview.spotify_tracks} 曲を、"
            "評価・タグ付け・評価履歴とともに削除\n"
            f"- 手動登録した曲 {preview.linked_manual_tracks} 曲から Spotify の情報"
            "（リンクなど）を削除。曲と評価は残ります\n"
            "- タグそのものは残ります",
            icon=":material/warning:",
        )
        st.download_button(
            "先に CSV でエクスポート（全曲）",
            data=tracks_to_csv(all_tracks),
            file_name="music_taste_library.csv",
            mime="text/csv",
            icon=":material/download:",
            disabled=not all_tracks,
        )
        confirm = st.checkbox("上記の内容を確認しました", key="confirm_spotify_disconnect")
        label = "連携を解除してデータを削除" if connected else "データを削除"
        if st.button(label, type="primary", disabled=not confirm):
            with open_session() as session:
                summary = disconnect_spotify(session, token_store(settings, get_engine()))
            st.session_state.pop(_LOGIN_URL_KEY, None)
            st.session_state.pop(_SEARCH_KEY, None)
            st.session_state.pop(_IMPORT_RESULT_KEY, None)
            flash(
                "success",
                f"Spotify の連携を解除しました（削除 {summary.deleted_tracks} 曲、"
                f"紐付け解除 {summary.unlinked_tracks} 曲）。",
            )
            st.rerun()
        st.caption(
            "Spotify 側でアプリへのアクセス許可も取り消す場合は、"
            "[Spotify のアカウントページ](https://www.spotify.com/account/apps/) で行ってください。"
        )
