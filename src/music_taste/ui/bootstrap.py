"""Process-wide resources shared across Streamlit reruns."""

from __future__ import annotations

import streamlit as st
from sqlalchemy.orm import Session, sessionmaker

from music_taste.config import get_settings
from music_taste.database import build_engine, build_session_factory
from music_taste.database.migrate import upgrade_to_head


@st.cache_resource
def get_session_factory() -> sessionmaker[Session]:
    url = get_settings().resolved_database_url
    upgrade_to_head(url)
    return build_session_factory(build_engine(url))
