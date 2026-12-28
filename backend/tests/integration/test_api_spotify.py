from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from music_taste.api.deps import get_engine
from music_taste.config import get_settings
from music_taste.database.base import utc_now
from music_taste.database.models import OAuthPending, Track
from music_taste.schemas.spotify import StoredToken
from music_taste.services.spotify.auth import TOKEN_URL
from music_taste.services.spotify.client import API_BASE
from music_taste.services.spotify.factory import token_store
from music_taste.services.spotify.pkce import PLAYLIST_SCOPES
from tests.spotify_data import search_json, token_json, track_json

REDIRECT = "https://music.example.com/api/spotify/callback"


@pytest.fixture(autouse=True)
def spotify_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID", "test-client")
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_REDIRECT_URI", REDIRECT)
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_RETURN_PATH", "/spotify")
    get_settings.cache_clear()


@pytest.fixture
def router() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as r:
        yield r


def connect() -> None:
    token_store(get_settings(), get_engine()).save(
        StoredToken(
            access_token="a",
            refresh_token="r",
            expires_at=utc_now() + timedelta(hours=1),
            display_name="Tester",
        )
    )


def count(model: type) -> int:
    with Session(get_engine()) as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def test_status(api: TestClient) -> None:
    assert api.get("/api/spotify/status").json()["connected"] is False

    connect()

    status = api.get("/api/spotify/status").json()
    assert status["configured"] is True and status["connected"] is True
    assert status["display_name"] == "Tester"
    assert status["attribution"]
    assert status["playlist_ready"] is False


def test_playlist_permission_is_reported(api: TestClient) -> None:
    token_store(get_settings(), get_engine()).save(
        StoredToken(
            access_token="a",
            refresh_token="r",
            expires_at=utc_now() + timedelta(hours=1),
            scope=" ".join(PLAYLIST_SCOPES),
        )
    )
    assert api.get("/api/spotify/status").json()["playlist_ready"] is True


def test_not_configured(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID")
    get_settings.cache_clear()

    assert api.get("/api/spotify/status").json()["configured"] is False
    response = api.post("/api/spotify/login")
    assert response.status_code == 503
    assert response.json()["code"] == "spotify_not_configured"


def test_login_round_trip(api: TestClient, router: respx.MockRouter) -> None:
    url = api.post("/api/spotify/login").json()["authorize_url"]
    params = parse_qs(urlparse(url).query)
    assert params["redirect_uri"] == [REDIRECT]
    assert params["code_challenge_method"] == ["S256"]
    assert set(PLAYLIST_SCOPES).issubset(params["scope"][0].split())
    router.post(TOKEN_URL).respond(200, json=token_json())
    router.get(f"{API_BASE}/me").respond(200, json={"id": "u1", "display_name": "Tester"})

    response = api.get(
        "/api/spotify/callback",
        params={"code": "auth-code", "state": params["state"][0]},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/spotify?spotify=connected"
    status = api.get("/api/spotify/status").json()
    assert status["connected"] is True and status["display_name"] == "Tester"
    assert count(OAuthPending) == 0


@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({"error": "access_denied", "state": "s"}, "cancelled"),
        ({"code": "c", "state": "forged"}, "failed"),
        ({}, "failed"),
    ],
)
def test_callback_failures_redirect_with_a_reason(
    api: TestClient, params: dict[str, str], reason: str
) -> None:
    response = api.get("/api/spotify/callback", params=params, follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == f"/spotify?spotify=error&reason={reason}"
    assert api.get("/api/spotify/status").json()["connected"] is False


def test_search_marks_tracks_already_in_the_library(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    router.get(f"{API_BASE}/search").respond(
        200, json=search_json([track_json("t1", "Blue"), track_json("t2", "Red")], total=2)
    )
    router.get(f"{API_BASE}/tracks/t1").respond(200, json=track_json("t1", "Blue"))

    added = api.post("/api/spotify/tracks", json={"spotify_id": "t1"}).json()
    result = api.get("/api/spotify/search", params={"q": "blue"}).json()

    assert added["created"] == 1
    assert result["total"] == 2
    assert [(i["name"], i["in_library"]) for i in result["items"]] == [
        ("Blue", True),
        ("Red", False),
    ]
    assert result["items"][0]["spotify_url"] == "https://open.spotify.com/track/t1"


def test_search_without_spotify_login(api: TestClient) -> None:
    response = api.get("/api/spotify/search", params={"q": "blue"})

    assert response.status_code == 403
    assert response.json()["code"] == "spotify_login_required"


def test_rate_limit(api: TestClient, router: respx.MockRouter) -> None:
    connect()
    router.get(f"{API_BASE}/search").respond(429, headers={"Retry-After": "12"})

    response = api.get("/api/spotify/search", params={"q": "blue"})

    assert response.status_code == 429
    assert response.headers["retry-after"] == "12"


def test_library_import_keeps_earlier_sources_when_a_later_one_fails(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    router.get(f"{API_BASE}/me/tracks").respond(
        200, json={"items": [{"track": track_json("t1")}, {"track": track_json(is_local=True)}]}
    )
    router.get(f"{API_BASE}/me/player/recently-played").respond(500)

    result = api.post(
        "/api/spotify/import", json={"sources": ["saved", "recent"], "saved_max": 100}
    ).json()

    [saved] = result["results"]
    assert saved["source"] == "saved"
    assert (saved["summary"]["created"], saved["summary"]["skipped"]) == (1, 1)
    assert result["error"]["code"] == "spotify_error"
    assert count(Track) == 1


def test_import_rejects_non_library_sources(api: TestClient) -> None:
    response = api.post("/api/spotify/import", json={"sources": ["manual"]})

    assert response.status_code == 422


def test_disconnect_needs_confirmation_and_deletes_spotify_data(api: TestClient) -> None:
    connect()
    api.post("/api/tracks", json={"title": "Mine", "artists": ["Me"]})

    assert api.post("/api/spotify/disconnect", json={}).status_code == 422
    preview = api.get("/api/spotify/disconnect").json()
    summary = api.post("/api/spotify/disconnect", json={"confirm": True}).json()

    assert preview == {"spotify_tracks": 0, "linked_manual_tracks": 0}
    assert summary == {"deleted_tracks": 0, "unlinked_tracks": 0}
    assert api.get("/api/spotify/status").json()["connected"] is False
    assert count(Track) == 1


def test_playlist_list_paginates_and_ignores_removed_items(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    route = router.get(f"{API_BASE}/me/playlists").respond(
        200,
        json={
            "items": [None, {"id": "p1", "name": "My list", "images": []}],
            "offset": 50,
            "total": 102,
            "next": "more",
        },
    )
    result = api.get("/api/spotify/playlists", params={"offset": 50}).json()
    assert dict(route.calls.last.request.url.params) == {"limit": "50", "offset": "50"}
    assert result["has_next"] is True and result["total"] == 102
    assert result["items"][0]["spotify_url"] == "https://open.spotify.com/playlist/p1"


def test_create_playlist_uses_selected_scores_and_skips_manual_tracks(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    for tid, score in (("t1", 4), ("t2", 5), ("t3", 3)):
        router.get(f"{API_BASE}/tracks/{tid}").respond(200, json=track_json(tid, tid))
        api.post("/api/spotify/tracks", json={"spotify_id": tid})
        track = next(t for t in api.get("/api/tracks").json() if t["title"] == tid)
        api.put(f"/api/tracks/{track['id']}/rating", json={"verdict": "like", "score": score})
    manual = api.post("/api/tracks", json={"title": "Manual", "artists": ["Me"]}).json()["track"]
    api.put(f"/api/tracks/{manual['id']}/rating", json={"verdict": "like", "score": 5})
    create = router.post(f"{API_BASE}/me/playlists").respond(
        201, json={"id": "p1", "name": "Favorites", "public": True}
    )
    add = router.post(f"{API_BASE}/playlists/p1/items").respond(201, json={"snapshot_id": "s"})

    response = api.post(
        "/api/spotify/playlists", json={"name": " Favorites ", "scores": [4, 5], "public": True}
    )

    assert response.status_code == 200
    assert (response.json()["added"], response.json()["skipped"]) == (2, 1)
    assert json.loads(create.calls.last.request.content) == {"name": "Favorites", "public": True}
    assert json.loads(add.calls.last.request.content) == {
        "uris": ["spotify:track:t1", "spotify:track:t2"]
    }


def test_playlist_rejects_empty_selection_and_reports_partial_failure(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    assert (
        api.post(
            "/api/spotify/playlists", json={"name": "X", "scores": [], "public": False}
        ).status_code
        == 422
    )
    assert (
        api.post(
            "/api/spotify/playlists", json={"name": "X", "scores": [5], "public": False}
        ).json()["code"]
        == "no_playlist_tracks"
    )
    router.get(f"{API_BASE}/tracks/t1").respond(200, json=track_json("t1"))
    api.post("/api/spotify/tracks", json={"spotify_id": "t1"})
    track = api.get("/api/tracks").json()[0]
    api.put(f"/api/tracks/{track['id']}/rating", json={"verdict": "like", "score": 5})
    router.post(f"{API_BASE}/me/playlists").respond(201, json={"id": "p1", "name": "X"})
    add = router.post(f"{API_BASE}/playlists/p1/items").respond(500)

    response = api.post(
        "/api/spotify/playlists", json={"name": "X", "scores": [5], "public": False}
    )
    assert response.status_code == 502
    assert response.json()["code"] == "playlist_partially_created"
    assert "https://open.spotify.com/playlist/p1" in response.json()["detail"]
    assert add.call_count == 1


def test_playlist_create_unknown_result_warns_before_retry(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    router.get(f"{API_BASE}/tracks/t1").respond(200, json=track_json("t1"))
    api.post("/api/spotify/tracks", json={"spotify_id": "t1"})
    track = api.get("/api/tracks").json()[0]
    api.put(f"/api/tracks/{track['id']}/rating", json={"verdict": "like", "score": 5})
    route = router.post(f"{API_BASE}/me/playlists").respond(503)

    response = api.post(
        "/api/spotify/playlists", json={"name": "X", "scores": [5], "public": False}
    )
    assert response.status_code == 502
    assert "再試行する前に" in response.json()["detail"]
    assert route.call_count == 1
