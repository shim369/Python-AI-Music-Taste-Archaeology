from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.api.deps import get_engine
from music_taste.config import get_settings
from music_taste.database.models import AnalysisRun, HypothesisCheck, RunStatus

URL = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
KEY = "test-gemini-key"


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch, api: TestClient) -> Iterator[respx.Route]:
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", KEY)
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_MODEL", "test-model")
    get_settings.cache_clear()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        yield router.post(URL)


def draft(**changes: Any) -> dict[str, Any]:
    return {
        "title": "哀愁のある曲を好きになりやすい",
        "description": "哀愁のある曲で好きの割合が高いためです。",
        "uncertainty": "曲数がまだ少なめです。",
        "tags": ["哀愁"],
        "metric": "like_rate",
        "direction": "higher",
        "genres": ["Shoegaze", 'bad" artist:"x'],
        **changes,
    }


def answer(*drafts: dict[str, Any]) -> httpx.Response:
    text = json.dumps({"hypotheses": list(drafts)}, ensure_ascii=False)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def add(api: TestClient, title: str, artist: str) -> int:
    response = api.post("/api/tracks", json={"title": title, "artists": [artist]})
    track_id: int = response.json()["track"]["id"]
    return track_id


def fill(api: TestClient, n: int = 6) -> int:
    """n liked tracks with the tag, n disliked ones without; returns the tag's ID."""
    tag: int = api.post("/api/tags", json={"name": "哀愁"}).json()["id"]
    for i in range(n):
        liked, other = add(api, f"好きな曲{i}", "歌手A"), add(api, f"別の曲{i}", "歌手B")
        api.post(
            f"/api/queue/{liked}", json={"rating": {"verdict": "like"}, "tag_ids": [tag]}
        ).raise_for_status()
        api.post(
            f"/api/queue/{other}", json={"rating": {"verdict": "dislike"}, "tag_ids": []}
        ).raise_for_status()
    return tag


def test_requires_login(client: TestClient) -> None:
    for method, path in (
        ("GET", "/api/hypotheses"),
        ("POST", "/api/hypotheses/generate"),
        ("DELETE", "/api/hypotheses/1"),
        ("GET", "/api/picks"),
    ):
        assert client.request(method, path).status_code == 401


def test_generates_checks_and_picks(api: TestClient, gemini: respx.Route) -> None:
    fill(api)
    waiting = add(api, "まだ聴いていない曲", "歌手A")
    gemini.return_value = answer(draft(), draft(tags=["知らないタグ"]))

    preview = api.get("/api/hypotheses").json()["preview"]["built"]["payload"]
    result = api.post("/api/hypotheses/generate")

    assert result.json() == {"created": 1, "known": 0, "dropped": 1}
    request = gemini.calls.last.request
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)
    body = json.loads(request.content)
    prompt = body["contents"][0]["parts"][0]["text"]
    # What was previewed is what is sent, and it names no music.
    assert json.loads(prompt.split("\n", 1)[1]) == preview
    whole = request.content.decode() + json.dumps(body, ensure_ascii=False)
    for private in ("歌手A", "歌手B", "好きな曲", "別の曲", "まだ聴いていない曲"):
        assert private not in whole

    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]
    assert hypothesis["judgement"]["verdict"] == "supported"
    assert (hypothesis["judgement"]["value_with"], hypothesis["judgement"]["value_without"]) == (
        1,
        0,
    )
    assert hypothesis["genres"] == ["shoegaze"]

    report = api.get("/api/picks").json()
    assert report["from_hypotheses"] is True
    [pick] = report["picks"]
    assert (pick["track"]["id"], pick["basis"], pick["match"]) == (waiting, "supported", "artist")

    with Session(get_engine()) as s:
        run = s.scalars(select(AnalysisRun)).one()
        assert run.status is RunStatus.OK
        assert run.llm_payload == preview
        assert len(s.scalars(select(HypothesisCheck)).all()) == 1


def test_the_same_claim_is_not_added_again_even_after_dismissing(
    api: TestClient, gemini: respx.Route
) -> None:
    fill(api)
    gemini.return_value = answer(draft())
    api.post("/api/hypotheses/generate")
    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]

    assert api.delete(f"/api/hypotheses/{hypothesis['id']}").status_code == 204
    assert api.get("/api/hypotheses").json()["hypotheses"] == []
    again = api.post("/api/hypotheses/generate").json()

    assert again == {"created": 0, "known": 1, "dropped": 0}
    assert api.get("/api/hypotheses").json()["hypotheses"] == []
    assert api.delete("/api/hypotheses/999").status_code == 404


def test_a_deleted_tag_makes_the_hypothesis_uncheckable(
    api: TestClient, gemini: respx.Route
) -> None:
    tag = fill(api)
    gemini.return_value = answer(draft())
    api.post("/api/hypotheses/generate")
    api.delete(f"/api/tags/{tag}")

    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]
    assert hypothesis["judgement"]["verdict"] == "not_evaluable"
    assert api.get("/api/picks").json()["picks"] == []


@pytest.mark.parametrize(
    ("response", "status", "code"),
    [
        (httpx.Response(429), 429, "gemini_rate_limited"),
        (httpx.Response(400), 502, "gemini_rejected"),
        (httpx.Response(404), 502, "gemini_rejected"),
        (httpx.Response(503), 502, "gemini_unavailable"),
        (httpx.Response(200, json={"candidates": []}), 502, "gemini_bad_response"),
        (httpx.Response(200, text="not json"), 502, "gemini_bad_response"),
        (answer({"title": "項目が足りない"}), 502, "gemini_bad_response"),
    ],
)
def test_failures_are_reported_and_recorded(
    api: TestClient, gemini: respx.Route, response: httpx.Response, status: int, code: str
) -> None:
    fill(api, 5)
    gemini.return_value = response

    result = api.post("/api/hypotheses/generate")

    assert (result.status_code, result.json()["code"]) == (status, code)
    assert KEY not in result.text
    with Session(get_engine()) as s:
        run = s.scalars(select(AnalysisRun)).one()
        assert run.status is RunStatus.ERROR
        assert run.error_message


def test_a_timeout_is_reported(api: TestClient, gemini: respx.Route) -> None:
    fill(api, 5)
    gemini.side_effect = httpx.ReadTimeout("slow")
    assert api.post("/api/hypotheses/generate").json()["code"] == "gemini_unavailable"


def test_too_few_ratings_ask_nothing_of_gemini(api: TestClient, gemini: respx.Route) -> None:
    fill(api, 2)

    result = api.post("/api/hypotheses/generate")

    assert (result.status_code, result.json()["code"]) == (409, "not_enough_ratings")
    assert api.get("/api/hypotheses").json()["preview"]["needed"] == 6
    assert not gemini.called


def test_without_a_key_tracks_are_still_picked_from_tag_tendencies(api: TestClient) -> None:
    fill(api)
    waiting = add(api, "まだ聴いていない曲", "歌手A")

    assert api.get("/api/hypotheses").json()["gemini_enabled"] is False
    result = api.post("/api/hypotheses/generate")
    assert (result.status_code, result.json()["code"]) == (503, "gemini_not_configured")

    report = api.get("/api/picks").json()
    assert report["from_hypotheses"] is False
    assert [p["track"]["id"] for p in report["picks"]] == [waiting]


def test_empty_library_explains_itself(api: TestClient) -> None:
    report = api.get("/api/picks").json()
    assert report["picks"] == []
    assert "評価待ちの曲がありません" in report["notes"][0]
