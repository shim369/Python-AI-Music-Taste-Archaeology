from __future__ import annotations

import streamlit as st

from music_taste.config import Settings


def render_integration_status(settings: Settings) -> None:
    """Sidebar badge showing which optional integrations are configured."""
    st.sidebar.caption("連携状態")
    if settings.spotify_enabled:
        st.sidebar.success("Spotify: 設定済み", icon=":material/check_circle:")
    else:
        st.sidebar.info("Spotify: 未設定（手動登録のみ）", icon=":material/info:")
    if settings.gemini_enabled:
        st.sidebar.success("Gemini: 設定済み（無料枠）", icon=":material/check_circle:")
    else:
        st.sidebar.info("Gemini: 未設定（AI分析は無効）", icon=":material/info:")
