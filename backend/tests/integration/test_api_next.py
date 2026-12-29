from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from music_taste.config import get_settings
from music_taste.services.spotify.client import API_BASE
from tests.integration.test_api_spotify import connect
from tests.spotify_data import search_json, track_json


@pytest.fixture
def router(monkeypatch: pytest.MonkeyPatch) -> Iterator[respx.MockRouter]:
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID", "test-client")
    get_settings.cache_clear()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as r:
        yield r


def start(api: TestClient) -> None:
    api.post("/api/tracks", json={"title": "手持ち", "artists": ["Artist"]})


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/next").status_code == 401
    assert client.put("/api/next/abc", json={"verdict": "like"}).status_code == 401


def test_works_without_spotify(api: TestClient) -> None:
    body = api.get("/api/next").json()
    assert body == {"songs": [], "stations": [], "spotify": "disconnected", "gemini": False}


def test_a_new_song_is_kept_changed_and_taken_back(
    api: TestClient, router: respx.MockRouter
) -> None:
    connect()
    start(api)
    router.get(f"{API_BASE}/search").mock(
        return_value=httpx.Response(200, json=search_json([track_json("new1", "知らない曲")]))
    )
    router.get(f"{API_BASE}/tracks/new1").mock(
        return_value=httpx.Response(200, json=track_json("new1", "知らない曲"))
    )

    [song] = api.get("/api/next").json()["songs"]
    assert (song["spotify_id"], song["track_id"], song["verdict"]) == ("new1", None, "unrated")
    assert len(api.get("/api/tracks").json()) == 1  # listening alone adds nothing

    liked = api.put("/api/next/new1", json={"verdict": "like"}).json()
    assert liked["verdict"] == "like"
    [stored] = [t for t in api.get("/api/tracks").json() if t["title"] == "知らない曲"]
    assert (stored["id"], stored["verdict"], stored["origins"]) == (
        liked["track_id"],
        "like",
        ["search"],
    )

    changed = api.put("/api/next/new1", json={"verdict": "dislike"}).json()
    assert (changed["track_id"], changed["verdict"]) == (liked["track_id"], "dislike")
    assert api.put("/api/next/new1", json={"verdict": None}).json()["verdict"] == "unrated"
    assert api.get("/api/next?seen=new1").json()["songs"] == []


def test_rejects_other_input(api: TestClient) -> None:
    assert api.put("/api/next/abc", json={"verdict": "neutral"}).status_code == 422
    assert api.put("/api/next/a-b", json={"verdict": "like"}).status_code == 422
    assert api.put("/api/next/abc", json={"verdict": "like"}).status_code == 403
    assert api.get("/api/next?station=t1").status_code == 404
