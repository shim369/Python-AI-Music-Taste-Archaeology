from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from music_taste.config import get_settings
from music_taste.database.migrate import PROJECT_ROOT
from music_taste.database.models import Verdict
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.library import LibraryService
from music_taste.ui.bootstrap import open_session, reset_engine

APP_PATH = PROJECT_ROOT / "src" / "music_taste" / "ui" / "app.py"
PAGES = [
    "dashboard",
    "music_library",
    "spotify_import",
    "taste_analysis",
    "ai_insights",
    "hypothesis_lab",
]


@pytest.fixture(autouse=True)
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield tmp_path
    reset_engine()


def page_app(page: str) -> AppTest:
    def script(page_name: str) -> None:
        import importlib

        importlib.import_module(f"music_taste.ui.pages.{page_name}").render()

    return AppTest.from_function(script, args=(page,), default_timeout=30)


def seed_library() -> None:
    with open_session() as session:
        library = LibraryService(session)
        tag = library.create_tag(TagInput(name="哀愁"))
        for i in range(6):
            t = library.add_manual_track(ManualTrackInput(title=f"Like {i}", artists=["A"]))
            library.submit_queue_item(
                t.track.id, RatingInput(verdict=Verdict.LIKE, score=5), [tag.id]
            )
        for i in range(6):
            t = library.add_manual_track(ManualTrackInput(title=f"Dislike {i}", artists=["B"]))
            library.submit_queue_item(t.track.id, RatingInput(verdict=Verdict.DISLIKE), [])
        library.add_manual_track(ManualTrackInput(title="Waiting", artists=["C"]))


def button(at: AppTest, label: str):  # type: ignore[no-untyped-def]
    return next(b for b in at.button if b.label == label)


def test_app_starts_without_credentials_and_creates_database(data_dir: Path) -> None:
    at = AppTest.from_file(str(APP_PATH), default_timeout=30).run()

    assert not at.exception
    assert at.title[0].value == "Dashboard"
    sidebar_text = " ".join(e.value for e in at.sidebar.info)
    assert "Spotify: 未設定" in sidebar_text
    assert "Gemini: 未設定" in sidebar_text
    assert (data_dir / "app.db").exists()


@pytest.mark.parametrize("page", PAGES)
def test_each_page_renders_on_empty_library(page: str) -> None:
    at = page_app(page).run()

    assert not at.exception
    assert len(at.title) == 1


@pytest.mark.parametrize("page", ["dashboard", "music_library", "taste_analysis"])
def test_pages_render_with_data(page: str) -> None:
    seed_library()

    at = page_app(page).run()

    assert not at.exception


def test_dashboard_shows_counts() -> None:
    seed_library()

    at = page_app("dashboard").run()

    metrics = {m.label: m.value for m in at.metric}
    assert metrics["登録楽曲"] == "13"
    assert metrics["評価済み"] == "12"
    assert metrics["評価待ち"] == "1"
    assert metrics["好き率"] == "50%"


def test_add_track_form_and_duplicate_error() -> None:
    at = page_app("music_library").run()
    next(t for t in at.text_input if t.label == "曲名 *").input("Song")
    next(t for t in at.text_area if t.label.startswith("アーティスト")).input("Artist")
    button(at, "登録").click().run()

    assert not at.exception
    assert any("登録しました" in s.value for s in at.success)

    next(t for t in at.text_input if t.label == "曲名 *").input("SONG")
    next(t for t in at.text_area if t.label.startswith("アーティスト")).input("artist")
    button(at, "登録").click().run()

    assert any("すでに登録されています" in e.value for e in at.error)


def test_add_track_validation_error_is_shown() -> None:
    at = page_app("music_library").run()
    next(t for t in at.text_input if t.label == "曲名 *").input("Song")
    button(at, "登録").click().run()

    assert not at.exception
    assert any("入力内容を確認してください" in e.value for e in at.error)


def test_rating_queue_saves_and_advances() -> None:
    with open_session() as session:
        library = LibraryService(session)
        library.add_manual_track(ManualTrackInput(title="First", artists=["A"]))
        library.add_manual_track(ManualTrackInput(title="Second", artists=["A"]))

    at = page_app("music_library").run()
    # Only the queue tab has a rating form until a library row is selected.
    form_radio = next(r for r in at.radio if r.label == "評価")
    form_radio.set_value(Verdict.LIKE)
    button(at, "保存して次へ").click().run()

    assert not at.exception
    with open_session() as session:
        tracks = {t.title: t for t in LibraryService(session).list_tracks()}
    assert tracks["First"].verdict is Verdict.LIKE
    assert tracks["First"].tags_reviewed is True
    assert tracks["Second"].verdict is Verdict.UNRATED


def test_rating_queue_skip() -> None:
    with open_session() as session:
        library = LibraryService(session)
        library.add_manual_track(ManualTrackInput(title="First", artists=["A"]))
        library.add_manual_track(ManualTrackInput(title="Second", artists=["A"]))

    at = page_app("music_library").run()
    button(at, "スキップ").click().run()

    assert not at.exception
    assert any("### Second" in m.value for m in at.markdown)


def test_create_tag() -> None:
    at = page_app("music_library").run()
    next(t for t in at.text_input if t.label == "新しいタグ").input("浮遊感")
    button(at, "追加").click().run()

    assert not at.exception
    with open_session() as session:
        assert [t.name for t in LibraryService(session).list_tags()] == ["浮遊感"]
