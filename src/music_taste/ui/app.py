"""Streamlit entry point: `uv run streamlit run src/music_taste/ui/app.py`."""

from __future__ import annotations

import streamlit as st

from music_taste.config import get_settings
from music_taste.ui.bootstrap import get_engine
from music_taste.ui.components.integration_status import render_integration_status
from music_taste.ui.pages import (
    ai_insights,
    dashboard,
    hypothesis_lab,
    music_library,
    spotify_import,
    taste_analysis,
)


def main() -> None:
    st.set_page_config(page_title="AI Music Taste Archaeology", layout="wide")
    get_engine()  # applies migrations on first run
    render_integration_status(get_settings())

    navigation = st.navigation(
        {
            "Library": [
                st.Page(
                    dashboard.render,
                    title=dashboard.TITLE,
                    url_path="dashboard",
                    icon=":material/dashboard:",
                    default=True,
                ),
                st.Page(
                    music_library.render,
                    title=music_library.TITLE,
                    url_path="library",
                    icon=":material/library_music:",
                ),
                st.Page(
                    spotify_import.render,
                    title=spotify_import.TITLE,
                    url_path="spotify",
                    icon=":material/download:",
                ),
            ],
            "Analysis": [
                st.Page(
                    taste_analysis.render,
                    title=taste_analysis.TITLE,
                    url_path="analysis",
                    icon=":material/bar_chart:",
                ),
                st.Page(
                    ai_insights.render,
                    title=ai_insights.TITLE,
                    url_path="insights",
                    icon=":material/psychology:",
                ),
                st.Page(
                    hypothesis_lab.render,
                    title=hypothesis_lab.TITLE,
                    url_path="hypotheses",
                    icon=":material/science:",
                ),
            ],
        }
    )
    navigation.run()


main()
