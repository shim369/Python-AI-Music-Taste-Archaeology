from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from sqlalchemy.orm import Session

from music_taste.services.spotify.client import API_BASE, DbResponseCache, SpotifyClient
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyRateLimitError,
    SpotifyRequestError,
    SpotifyResponseError,
    SpotifyUnavailableError,
)
from tests.spotify_data import search_json, track_json


class FakeAuth:
    def __init__(self) -> None:
        self.token = "tok-1"
        self.refreshes = 0

    def access_token(self) -> str:
        return self.token

    def refresh(self) -> object:
        self.refreshes += 1
        self.token = f"tok-{self.refreshes + 1}"
        return None


@pytest.fixture
def router() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=API_BASE, assert_all_mocked=True, assert_all_called=False) as r:
        yield r


@pytest.fixture
def auth() -> FakeAuth:
    return FakeAuth()


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def client(
    auth: FakeAuth, session: Session, router: respx.MockRouter, sleeps: list[float]
) -> Iterator[SpotifyClient]:
    with httpx.Client() as http:
        yield SpotifyClient(
            auth=auth, http=http, cache=DbResponseCache(session), sleep=sleeps.append
        )


def test_search_sends_bearer_token_and_caps_limit(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    route = router.get("/search").respond(200, json=search_json([track_json()], total=31))

    page = client.search_tracks("  blue  ", offset=10, limit=50)

    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer tok-1"
    assert dict(request.url.params) == {"q": "blue", "type": "track", "limit": "10", "offset": "10"}
    assert page.total == 31
    track = page.items[0]
    assert (track.id, track.name, track.isrc) == ("trk1", "Song", "ISRCtrk1")
    assert track.spotify_url == "https://open.spotify.com/track/trk1"
    assert track.album is not None and track.album.best_image_url() == "https://i.scdn.co/300"


def test_blank_search_makes_no_request(client: SpotifyClient, router: respx.MockRouter) -> None:
    assert client.search_tracks("   ").items == []
    assert not router.calls


def test_search_and_track_responses_are_cached(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    search = router.get("/search").respond(200, json=search_json([track_json()]))
    single = router.get("/tracks/trk1").respond(200, json=track_json())

    for _ in range(2):
        client.search_tracks("blue")
        client.get_track("trk1")

    assert search.call_count == 1
    assert single.call_count == 1


def test_expired_cache_entry_is_refetched(
    session: Session, router: respx.MockRouter, auth: FakeAuth
) -> None:
    now = [datetime(2026, 10, 15, tzinfo=UTC)]
    route = router.get("/tracks/trk1").respond(200, json=track_json())
    with httpx.Client() as http:
        client = SpotifyClient(auth=auth, http=http, cache=DbResponseCache(session, lambda: now[0]))
        client.get_track("trk1")
        now[0] += timedelta(days=8)
        client.get_track("trk1")

    assert route.call_count == 2


def test_user_endpoints_are_not_cached(client: SpotifyClient, router: respx.MockRouter) -> None:
    route = router.get("/me").respond(200, json={"id": "u1", "display_name": "Me"})

    client.me()
    client.me()

    assert route.call_count == 2


def test_401_refreshes_once_and_retries(
    client: SpotifyClient, router: respx.MockRouter, auth: FakeAuth
) -> None:
    route = router.get("/me")
    route.side_effect = [httpx.Response(401), httpx.Response(200, json={"id": "u1"})]

    assert client.me().id == "u1"

    assert auth.refreshes == 1
    assert route.calls[1].request.headers["Authorization"] == "Bearer tok-2"


def test_repeated_401_requires_login(
    client: SpotifyClient, router: respx.MockRouter, auth: FakeAuth
) -> None:
    router.get("/me").respond(401)

    with pytest.raises(SpotifyAuthError):
        client.me()

    assert auth.refreshes == 1


def test_429_reports_retry_after_and_quota(
    client: SpotifyClient, router: respx.MockRouter, sleeps: list[float]
) -> None:
    route = router.get("/me")
    route.return_value = httpx.Response(
        429,
        headers={"Retry-After": "30"},
        json={"error": {"status": 429, "message": "Too many", "reason": "QUOTA_EXCEEDED"}},
    )
    with pytest.raises(SpotifyRateLimitError) as exc:
        client.me()
    assert (exc.value.retry_after, exc.value.quota_exceeded) == (30, True)
    assert "30秒" in str(exc.value)

    route.return_value = httpx.Response(429)
    with pytest.raises(SpotifyRateLimitError) as exc:
        client.me()
    assert (exc.value.retry_after, exc.value.quota_exceeded) == (None, False)
    assert route.call_count == 2  # never retried automatically
    assert sleeps == []


def test_5xx_is_retried_once(
    client: SpotifyClient, router: respx.MockRouter, sleeps: list[float]
) -> None:
    route = router.get("/me")
    route.side_effect = [httpx.Response(503), httpx.Response(200, json={"id": "u1"})]

    assert client.me().id == "u1"
    assert sleeps == [1.0]


def test_persistent_5xx_is_unavailable(client: SpotifyClient, router: respx.MockRouter) -> None:
    route = router.get("/me").respond(502)

    with pytest.raises(SpotifyUnavailableError, match="502"):
        client.me()
    assert route.call_count == 2


def test_timeout_is_retried_then_unavailable(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    route = router.get("/me")
    route.side_effect = httpx.ReadTimeout("slow")

    with pytest.raises(SpotifyUnavailableError) as exc:
        client.me()
    assert route.call_count == 2
    assert exc.value.__cause__ is None

    route.side_effect = [httpx.ConnectError("down"), httpx.Response(200, json={"id": "u1"})]
    assert client.me().id == "u1"


def test_other_4xx_surfaces_spotify_message(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    router.get("/tracks/gone").respond(
        403, json={"error": {"status": 403, "message": "Forbidden endpoint"}}
    )

    with pytest.raises(SpotifyRequestError, match="Forbidden endpoint") as exc:
        client.get_track("gone")
    assert exc.value.status == 403


def test_playlist_add_chunks_requests_at_100(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    import json

    route = router.post("/playlists/p1/items").respond(201, json={"snapshot_id": "s"})
    client.add_playlist_tracks("p1", [f"t{i}" for i in range(101)])
    bodies = [json.loads(call.request.content) for call in route.calls]
    assert [len(body["uris"]) for body in bodies] == [100, 1]
    assert bodies[1]["uris"] == ["spotify:track:t100"]


def test_unexpected_body_is_a_response_error(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    router.get("/me").respond(200, json={"display_name": "no id"})
    with pytest.raises(SpotifyResponseError):
        client.me()

    router.get("/tracks/x").respond(200, text="<html>")
    with pytest.raises(SpotifyResponseError):
        client.get_track("x")


def test_saved_tracks_pages_until_max_items(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    def page(request: httpx.Request) -> httpx.Response:
        offset, limit = int(request.url.params["offset"]), int(request.url.params["limit"])
        items = [{"track": track_json(f"t{i}")} for i in range(offset, min(offset + limit, 120))]
        nxt = "more" if offset + limit < 120 else None
        return httpx.Response(
            200, json={"items": items, "total": 120, "offset": offset, "next": nxt}
        )

    route = router.get("/me/tracks").mock(side_effect=page)

    tracks = client.saved_tracks(max_items=70)
    assert [t.id for t in tracks] == [f"t{i}" for i in range(70)]
    assert [dict(c.request.url.params) for c in route.calls] == [
        {"limit": "50", "offset": "0"},
        {"limit": "20", "offset": "50"},
    ]

    assert len(client.saved_tracks(max_items=1000)) == 120


def test_saved_tracks_skips_removed_entries(
    client: SpotifyClient, router: respx.MockRouter
) -> None:
    router.get("/me/tracks").respond(
        200, json={"items": [{"track": None}, {"track": track_json()}], "next": None}
    )

    assert [t.id for t in client.saved_tracks(max_items=50)] == ["trk1"]


def test_top_and_recent_tracks(client: SpotifyClient, router: respx.MockRouter) -> None:
    top = router.get("/me/top/tracks").respond(200, json={"items": [track_json("a")]})
    router.get("/me/player/recently-played").respond(
        200,
        json={"items": [{"track": track_json("b"), "played_at": "2026-10-15T00:00:00Z"}]},
    )

    assert [t.id for t in client.top_tracks("short_term")] == ["a"]
    assert dict(top.calls.last.request.url.params) == {"time_range": "short_term", "limit": "50"}
    assert [t.id for t in client.recently_played()] == ["b"]
