from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import respx
from sqlalchemy import func, select
from streamlit.testing.v1 import AppTest

from music_taste.config import get_settings
from music_taste.database.base import utc_now
from music_taste.database.models import OAuthPending, Track, TrackOriginKind
from music_taste.schemas.library import ManualTrackInput
from music_taste.schemas.spotify import SpotifyTrack, StoredToken
from music_taste.services.library import LibraryService
from music_taste.services.spotify.auth import TOKEN_URL
from music_taste.services.spotify.client import API_BASE
from music_taste.services.spotify.factory import token_store
from music_taste.services.spotify.importer import SpotifyImporter
from music_taste.ui.bootstrap import get_engine, open_session, reset_engine
from tests.integration.test_ui_smoke import APP_PATH, page_app
from tests.spotify_data import search_json, token_json, track_json


@pytest.fixture(autouse=True)
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID", "test-client")
    get_settings.cache_clear()
    yield tmp_path
    reset_engine()


@pytest.fixture
def router() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as r:
        yield r


def login() -> None:
    token_store(get_settings(), get_engine()).save(
        StoredToken(
            access_token="a",
            refresh_token="r",
            expires_at=utc_now() + timedelta(hours=1),
            display_name="Tester",
        )
    )


def pending_count() -> int:
    with open_session() as session:
        return session.scalar(select(func.count()).select_from(OAuthPending)) or 0


def track_count() -> int:
    with open_session() as session:
        return session.scalar(select(func.count()).select_from(Track)) or 0


def link_buttons(at: AppTest) -> list[object]:
    return list(at.get("link_button"))


def test_not_configured_shows_setup_help(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID")
    get_settings.cache_clear()

    at = page_app("spotify_import").run()

    assert not at.exception
    assert "未設定" in at.info[0].value
    assert not link_buttons(at)


def test_login_button_reuses_one_pending_login_across_reruns() -> None:
    at = page_app("spotify_import").run()
    at.run()

    assert not at.exception
    [button] = link_buttons(at)
    url = button.proto.url  # type: ignore[attr-defined]
    params = parse_qs(urlparse(url).query)
    assert params["client_id"] == ["test-client"]
    assert params["redirect_uri"] == ["http://127.0.0.1:8501/"]
    assert pending_count() == 1


def test_oauth_callback_stores_token_and_opens_spotify_page(router: respx.MockRouter) -> None:
    at = page_app("spotify_import").run()  # creates the pending login
    state = parse_qs(urlparse(link_buttons(at)[0].proto.url).query)["state"][0]  # type: ignore[attr-defined]
    router.post(TOKEN_URL).respond(200, json=token_json())
    router.get(f"{API_BASE}/me").respond(200, json={"id": "u1", "display_name": "Tester"})

    app = AppTest.from_file(str(APP_PATH), default_timeout=30)
    app.query_params["code"] = "auth-code"
    app.query_params["state"] = state
    app.run()

    assert not app.exception
    token = token_store(get_settings(), get_engine()).load()
    assert token is not None and token.display_name == "Tester"
    assert pending_count() == 0
    assert "code" not in app.query_params
    assert any("Spotify に接続しました" in s.value for s in app.success)


def test_oauth_callback_with_unknown_state_shows_error() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=30)
    app.query_params["code"] = "auth-code"
    app.query_params["state"] = "forged"
    app.run()

    assert not app.exception
    assert token_store(get_settings(), get_engine()).load() is None
    assert any("ログイン要求が見つかりません" in e.value for e in app.error)


def test_oauth_denied_by_user() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=30)
    app.query_params["error"] = "access_denied"
    app.query_params["state"] = "s"
    app.run()

    assert not app.exception
    assert any("キャンセル" in e.value for e in app.error)


def test_search_and_register(router: respx.MockRouter) -> None:
    login()
    router.get(f"{API_BASE}/search").respond(
        200, json=search_json([track_json("t1", "Blue"), track_json("t2", "Red")], total=2)
    )
    at = page_app("spotify_import").run()
    assert "Tester" in at.success[0].value

    at.text_input[0].input("blue")
    at.button[0].click().run()  # form submit
    assert not at.exception
    add = [b for b in at.button if b.label == "登録"]
    assert len(add) == 2

    add[0].click().run()

    assert not at.exception
    assert track_count() == 1
    assert any("「Blue」を登録しました" in s.value for s in at.success)
    assert [b.label for b in at.button if b.key and b.key.startswith("sp_add_")] == [
        "登録済み",
        "登録",
    ]


def test_rate_limit_is_shown_without_crashing(router: respx.MockRouter) -> None:
    login()
    router.get(f"{API_BASE}/search").respond(429, headers={"Retry-After": "12"})
    at = page_app("spotify_import").run()

    at.text_input[0].input("blue")
    at.button[0].click().run()

    assert not at.exception
    assert any("12秒" in e.value for e in at.error)


def test_library_import_reports_counts(router: respx.MockRouter) -> None:
    login()
    router.get(f"{API_BASE}/me/tracks").respond(
        200, json={"items": [{"track": track_json("t1")}, {"track": track_json(is_local=True)}]}
    )
    at = page_app("spotify_import").run()

    next(b for b in at.button if b.label == "取り込む").click().run()

    assert not at.exception
    assert track_count() == 1
    frame = at.dataframe[0].value
    assert frame.iloc[0].to_dict() == {
        "取り込み元": "保存済み",
        "新規": 1,
        "手動登録に紐付け": 0,
        "登録済み": 0,
        "スキップ": 1,
    }


def test_disconnect_deletes_token_and_spotify_tracks() -> None:
    login()
    with open_session() as session:
        LibraryService(session).add_manual_track(ManualTrackInput(title="Mine", artists=["Me"]))
        SpotifyImporter(session).import_tracks(
            [SpotifyTrack.model_validate(track_json())], TrackOriginKind.SAVED
        )
    at = page_app("spotify_import").run()
    button = next(b for b in at.button if b.label == "連携を解除してデータを削除")
    assert button.disabled

    at.checkbox(key="confirm_spotify_disconnect").check().run()
    next(b for b in at.button if b.label == "連携を解除してデータを削除").click().run()

    assert not at.exception
    assert token_store(get_settings(), get_engine()).load() is None
    assert track_count() == 1
    assert link_buttons(at)  # back to the login screen
    assert any("連携を解除しました" in s.value for s in at.success)


def test_spotify_data_can_be_erased_after_token_loss() -> None:
    with open_session() as session:
        SpotifyImporter(session).import_tracks(
            [SpotifyTrack.model_validate(track_json())], TrackOriginKind.SAVED
        )
    at = page_app("spotify_import").run()

    at.checkbox(key="confirm_spotify_disconnect").check().run()
    next(b for b in at.button if b.label == "データを削除").click().run()

    assert not at.exception
    assert track_count() == 0
