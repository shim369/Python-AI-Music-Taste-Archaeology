from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from music_taste.config import get_settings
from music_taste.database.migrate import PROJECT_ROOT

APP_PATH = PROJECT_ROOT / "src" / "music_taste" / "ui" / "app.py"
PAGES = [
    "dashboard",
    "music_library",
    "spotify_import",
    "taste_analysis",
    "ai_insights",
    "hypothesis_lab",
]


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    return tmp_path


def test_app_starts_without_credentials_and_creates_database(data_dir: Path) -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30).run()

    assert not at.exception
    assert at.title[0].value == "Dashboard"
    sidebar_text = " ".join(e.value for e in at.sidebar.info)
    assert "Spotify: 未設定" in sidebar_text
    assert "Gemini: 未設定" in sidebar_text
    assert (data_dir / "app.db").exists()


@pytest.mark.parametrize("page", PAGES)
def test_each_page_renders(page: str) -> None:
    def script(page_name: str) -> None:
        import importlib

        importlib.import_module(f"music_taste.ui.pages.{page_name}").render()

    at = AppTest.from_function(script, args=(page,), default_timeout=30).run()

    assert not at.exception
    assert len(at.title) == 1
