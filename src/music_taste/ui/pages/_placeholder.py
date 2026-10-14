from __future__ import annotations

import streamlit as st


def render_placeholder(title: str, planned: list[str]) -> None:
    st.title(title)
    st.info("このページは実装予定です。", icon=":material/construction:")
    st.markdown("\n".join(f"- {item}" for item in planned))
